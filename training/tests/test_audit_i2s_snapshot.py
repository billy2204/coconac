import zlib

import pytest

from scripts.audit_i2s_snapshot import audit


def test_snapshot_roundtrip_and_zero_runs(tmp_path):
    pcm = [-8388608, -1, 0, 0, 1, 0, 8388607]
    raw = b"".join(b"\x99" + x.to_bytes(3, "little", signed=True) for x in pcm)
    log = (
        f"AUDIO format=s32le rate=16000 payload_bits=24 shift=8 frames=7 "
        f"bytes=28 crc={zlib.crc32(raw):08x}\nMICSTAT active=1\n"
    )
    metrics = audit(raw, log, tmp_path / "out.wav")
    assert metrics["wav_round_trip_exact"] and metrics["samples"] == 7
    assert metrics["zero_samples"] == 3 and metrics["max_consecutive_zeros"] == 2
    assert metrics["clipped_samples"] == 2
    with pytest.raises(ValueError, match="CRC"):
        audit(bytes(28), log, tmp_path / "bad.wav")
    assert not (tmp_path / "bad.wav").exists()
