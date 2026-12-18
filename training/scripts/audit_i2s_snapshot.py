"""Audit a MIC READ serial snapshot without assigning a fruit label."""

import argparse
import json
import wave
import zlib
from hashlib import sha256
from pathlib import Path

import numpy as np


def audit(raw: bytes, log: str, wav: Path):
    def fields(line):
        return dict(token.split("=", 1) for token in line.split() if "=" in token)

    lines = log.splitlines()
    header = fields(next(line for line in lines if line.startswith("AUDIO ")))
    final = fields([line for line in lines if line.startswith("MICSTAT ")][-1])
    if (header["format"], header["rate"], header["payload_bits"], header["shift"]) != (
        "s32le",
        "16000",
        "24",
        "8",
    ):
        raise ValueError("Unexpected I2S snapshot format")
    if not raw or len(raw) != int(header["bytes"]) or len(raw) != 4 * int(header["frames"]):
        raise ValueError("Frame count mismatch")
    if zlib.crc32(raw) != int(header["crc"], 16):
        raise ValueError("Snapshot CRC mismatch")
    pcm = np.frombuffer(raw, dtype="<i4") >> 8
    packed = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 4)[:, 1:].tobytes()
    with wave.open(str(wav), "wb") as out:
        out.setparams((1, 3, 16000, 0, "NONE", "not compressed"))
        out.writeframes(packed)
    with wave.open(str(wav), "rb") as src:
        decoded = np.frombuffer(src.readframes(src.getnframes()), dtype="u1").reshape(-1, 3)
        padded = np.pad(decoded, ((0, 0), (1, 0))).view("<i4").ravel()
        if not np.array_equal(pcm, padded >> 8):
            raise ValueError("WAV round trip mismatch")
    x = pcm / 8388608.0
    edges = np.diff(np.r_[0, (pcm == 0).astype(int), 0])
    runs = np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)

    def dbfs(value):
        return float(20 * np.log10(value)) if value > 0 else None

    return {
        "source": "INMP441, ESP32-S3 raw USB snapshot, background only",
        "maturity_accuracy_evaluated": False,
        "acoustic_tap_response_verified": False,
        "header": header,
        "final_counters": final,
        "crc32_verified": True,
        "wav_round_trip_exact": True,
        "samples": len(pcm),
        "seconds": len(pcm) / 16000,
        "rms_dbfs": dbfs(np.sqrt(np.mean(x * x))),
        "peak_dbfs": dbfs(np.max(np.abs(x))),
        "dc": float(x.mean()),
        "clipped_samples": int((np.abs(pcm) >= 8388592).sum()),
        "zero_samples": int((pcm == 0).sum()),
        "max_consecutive_zeros": int(runs.max(initial=0)),
        "raw_sha256": sha256(raw).hexdigest(),
        "wav_sha256": sha256(wav.read_bytes()).hexdigest(),
        "serial_log_sha256": sha256(log.encode()).hexdigest(),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    directory = cli.parse_args().directory
    result = audit(
        (directory / "capture.s32le").read_bytes(),
        (directory / "serial.log").read_text(),
        directory / "capture-24bit.wav",
    )
    print(json.dumps(result, indent=2, allow_nan=False))
