"""Inspect I2S and the Mac input, or compare an existing pair of recordings."""

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np

from scripts.analyze_field_taps import alignment, audio
from scripts.mic_device import board, command, fields, input_device
from scripts.prepare_field_dataset import verified


def level(x):
    def dbfs(value):
        return round(float(20 * np.log10(value)), 2) if value else None

    return dict(
        rms_dbfs=dbfs(np.sqrt(np.mean(x * x))),
        peak_dbfs=dbfs(np.max(np.abs(x))),
        dc=float(np.mean(x)),
        clipped=int(np.count_nonzero(np.abs(x) >= 0.9999)),
        zeros=int(np.count_nonzero(x == 0)),
    )


def compare(folder):
    meta = json.loads((folder / "fruit.json").read_text())
    log = verified(folder, meta)
    esp, mac = audio(folder / "esp-raw.wav"), audio(folder / "mac.wav")
    lag, corr = alignment(esp, mac)
    part = esp[lag : lag + len(mac)]
    if len(part) != len(mac):
        raise ValueError("Incomplete overlap between the two microphones")
    counters = [fields(s) for s in log.splitlines() if "MICSTAT " in s]
    return dict(
        esp=level(part),
        mac=level(mac),
        lag_ms=lag / 16,
        correlation=round(corr, 4),
        synchronized=corr >= 0.5,
        mac_errors=meta.get("audio_errors", []),
        i2s_errors={
            key: max((int(c[key]) for c in counters if key in c), default=None)
            for key in ("read_errors", "dma_overflows")
        },
    )


def check(mac, mic, out):
    import sounddevice as sd

    device = input_device(mic)
    with board(mac) as (port, fw):
        first = fields(command(port, "MICSTAT", "MICSTAT "))
        time.sleep(0.3)
        last = fields(command(port, "MICSTAT", "MICSTAT "))
        if (
            last.get("active") != "1"
            or last.get("rate") != "16000"
            or int(last["samples"]) <= int(first["samples"])
            or any(int(last[k]) != int(first[k]) for k in ("read_errors", "dma_overflows"))
        ):
            raise RuntimeError("I2S stalled, misconfigured or losing samples")
        result = dict(input_name=sd.query_devices(device, "input")["name"], firmware=fw, i2s=last)
        if out:
            from scripts.record_field_series import record

            out.mkdir(parents=True, exist_ok=False)
            print("Gõ thử sau 1 giây. Đang thu hai mic trong 6 giây.", flush=True)
            record(
                port,
                out,
                device,
                dict(fruit_id=None, label=None, firmware=fw, session=out.name),
                continuous=True,
                duration=6,
            )
            result["audio"] = compare(out)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--folder", type=Path, help="Read paired WAVs and metadata from this folder"
    )
    source.add_argument("--mac", help="ESP32-S3 base MAC")
    parser.add_argument("--mic", help="Input name on macOS")
    parser.add_argument(
        "--record", type=Path, help="Capture six seconds into a new local directory"
    )
    args = parser.parse_args()
    if args.folder and (args.mic or args.record):
        parser.error("--record and --mic require --mac")
    os.umask(0o077)
    print(
        json.dumps(
            compare(args.folder) if args.folder else check(args.mac, args.mic, args.record),
            indent=2,
            allow_nan=False,
        )
    )
