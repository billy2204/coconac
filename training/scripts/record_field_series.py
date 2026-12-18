"""Record one physical fruit on macOS and ESP32-S3. UART only, no flash or Wi-Fi."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
import zlib
from pathlib import Path

import numpy as np
import sounddevice as sd
from scipy.io import wavfile
from scipy.signal import resample_poly

from scripts.mic_device import board, command, input_device


def ask(message):
    script = """on run argv
    activate
    display dialog (item 1 of argv) buttons {"Dừng","Thu"} default button "Thu" with title "CoCoNac" giving up after 150
    end run"""
    reply = subprocess.run(
        ["osascript", "-e", script, message], capture_output=True, text=True, check=True
    ).stdout.strip()
    print("Dialog", reply, flush=True)
    return (reply == "Thu" or "button returned:Thu" in reply) and "gave up:true" not in reply


def snapshot(port, path, ms, log):
    header = command(port, f"MIC READ {ms}", "AUDIO ")
    print(header, file=log)
    if "format=s32le rate=16000 payload_bits=24 shift=8" not in header:
        raise ValueError("Unexpected mic configuration")
    fields = dict(re.findall(r"(\w+)=(\w+)", header))
    size = int(fields["bytes"])
    if size != 64 * ms or int(fields["frames"]) != 16 * ms:
        raise ValueError("Invalid sample count")
    data = bytearray()
    deadline = time.monotonic() + 19
    while len(data) < size and time.monotonic() < deadline:
        data += port.read(min(size - len(data), 32768))
    if len(data) != size or zlib.crc32(data) != int(fields["crc"], 16):
        raise ValueError("Mic transfer length or CRC mismatch")
    if (
        port.readline().strip()
        or port.readline().strip() != f"AUDIO_DONE sent={size} expected={size}".encode()
    ):
        raise ValueError("Missing mic transfer acknowledgement")
    wavfile.write(path, 16000, np.frombuffer(data, "<i4"))
    return int(fields["first"])


def record(port, folder, device, metadata, *, continuous=False, duration=None):
    chunks, errors, taps = [], [], []

    def receive(data, frames, timing, status):
        if status:
            errors.append(str(status))
        chunks.append(data[:, 0].copy())

    fs = int(sd.query_devices(device, "input")["default_samplerate"])
    accepted = None
    onset = None
    with (folder / "uart.log").open("w") as log:
        with sd.InputStream(
            device=device,
            samplerate=fs,
            channels=1,
            callback=receive,
            blocksize=1024,
            dtype="float32",
        ):
            start = time.monotonic()
            next_status = start
            while time.monotonic() - start < (duration or (26 if continuous else 23)):
                if time.monotonic() >= next_status:
                    port.write(b"AUTO INFO\nMICSTAT\n")
                    next_status += 4
                line = port.readline().decode(errors="replace").strip()
                if not line.startswith(("AUTO", "MICSTAT", "ERR")):
                    continue
                print("%.3f" % (time.monotonic() - start), line, file=log, flush=True)
                if line.startswith("AUTOGATE accepted=1"):
                    onset = int(re.search(r"onset=(\d+)", line)[1])
                elif line.startswith("AUTOTIMEOUT"):
                    if continuous:
                        continue
                    taps.clear()
                elif line.startswith("AUTOTAP "):
                    if onset is None:
                        raise ValueError("Missing onset")
                    taps.append(dict(session_id=int(re.search(r"id=(\d+)", line)[1]), onset=onset))
                    print(line[:100], flush=True)
                    onset = None
                elif line.startswith("AUTOFRUIT "):
                    print(line, flush=True)
                    if continuous or "state=more" in line:
                        continue
                    if "state=accepted" in line:
                        accepted = int(re.search(r"id=(\d+)", line)[1])
                    time.sleep(0.5)
                    break
        ms = min(30000, int(1000 * (time.monotonic() - start)) + 1800)
        first = snapshot(port, folder / "esp-raw.wav", ms, log)
    mac = resample_poly(np.concatenate(chunks), 16000, fs)
    wavfile.write(folder / "mac.wav", 16000, np.int16(np.clip(mac, -1, 1) * 32767))
    for tap in taps:
        tap["onset"] -= first
    good = (
        not errors
        and 5 <= len(taps) <= 7
        and all(t["session_id"] == accepted and 160 <= t["onset"] <= 16 * ms - 3040 for t in taps)
    )
    rec = dict(
        **metadata,
        taps=taps,
        esp_first_sample=first,
        sample_rate=16000,
        confirmed=False,
        verification="unopened_user_reported",
        audio_errors=errors,
        split="pending_review" if continuous else ("development_only" if good else "exclude"),
        sha256={
            n: hashlib.sha256((folder / n).read_bytes()).hexdigest()
            for n in ("esp-raw.wav", "mac.wav", "uart.log")
        },
    )
    (folder / "fruit.json").write_text(json.dumps(rec, indent=2) + "\n")
    return good


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fruit", required=True, help="Stable physical fruit ID across all sessions"
    )
    parser.add_argument("--label", choices=["premature", "mature", "overmature"], required=True)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--mic", help="Audio input name (default: system input)")
    parser.add_argument("--mac", required=True, help="ESP32-S3 base MAC as xx:xx:xx:xx:xx:xx")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    device = input_device(args.mic)
    name = {"premature": "non", "mature": "vừa", "overmature": "già"}[args.label]
    args.out.mkdir(parents=True, exist_ok=False)
    done = 0
    for attempt in range(1, args.count + 6):
        if not ask(
            f"Dừa {name} · Lượt {done + 1}/{args.count}. Bấm Thu, đợi 2 giây, gõ cách nhau 1,2 giây. Dừng khi có kết quả và chờ hộp thoại tiếp. Hai mic thu tối đa 23 giây."
        ):
            break
        with board(args.mac) as (port, ota):
            state = command(port, "AUTO INFO", "AUTO ")
            if "count=0 " not in state:
                print("Partial ID. Wait for timeout.", flush=True)
                time.sleep(10)
                continue
            out = args.out / f"{attempt:02d}"
            out.mkdir()
            print(out, state, flush=True)
            ok = record(
                port,
                out,
                device,
                dict(fruit_id=args.fruit, label=args.label, firmware=ota, session=args.out.name),
            )
            done += int(ok)
            print("saved", attempt, ok, "complete", done, flush=True)
        if done == args.count:
            break
    print("completed", done, flush=True)


if __name__ == "__main__":
    main()
