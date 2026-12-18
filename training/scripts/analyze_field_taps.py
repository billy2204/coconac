"""Audit paired Mac/I2S WAV and UART records without treating a session as a fruit."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, correlate, sosfilt, sosfiltfilt

RATE = 16000


def audio(path: Path):
    rate, raw = wavfile.read(path)
    if rate != RATE or raw.ndim != 1 or raw.dtype not in (np.int32, np.int16):
        raise ValueError(f"Unexpected PCM format in {path}")
    if raw.dtype == np.int32:
        raw = raw & -256
    return raw.astype(np.float64) / (2 ** (raw.dtype.itemsize * 8 - 1))


def alignment(esp, mac):
    filt = butter(4, [130, 5200], fs=RATE, btype="bandpass", output="sos")

    def envelope(x):
        y = sosfiltfilt(filt, x)
        z = np.sqrt(np.mean(y[: len(y) // 16 * 16].reshape(-1, 16) ** 2, axis=1))
        return z - z.mean()

    x, y = envelope(esp), envelope(mac)
    if len(y) > len(x) or not x.std() or not y.std():
        raise ValueError("Need non-silent WAVs with ESP containing Mac interval")
    c = correlate(x, y, mode="valid")
    sums = np.r_[0.0, np.cumsum(x * x)]
    c /= np.sqrt(np.maximum(1.0e-18, sums[len(y) :] - sums[: -len(y)]) * np.sum(y * y))
    i = int(c.argmax())
    return i * 16, float(c[i])


def window_stats(x, onsets):
    h = butter(4, 80, btype="highpass", fs=RATE, output="sos")
    y = sosfilt(h, x)
    freq = np.fft.rfftfreq(3200, 1 / RATE)
    peaks, low, dc = [], [], []
    for i in onsets:
        if i < 160 or i + 3040 > len(x):
            continue
        raw = x[i - 160 : i + 3040]
        power = abs(np.fft.rfft(raw)) ** 2
        if power.sum() == 0:
            continue
        low.append(power[freq < 80].sum() / power.sum())
        dc.append(abs(raw.mean()))
        spectrum = abs(np.fft.rfft(y[i - 160 : i + 3040])) ** 2
        peaks.append(float(freq[16 + spectrum[16:].argmax()]))
    return {
        "windows": len(peaks),
        "peak_hz": peaks,
        "dc_abs": float(np.median(dc)) if dc else None,
        "power_below_80": float(np.median(low)) if low else None,
    }


def audit(folder: Path):
    meta = json.loads((folder / "fruit.json").read_text())
    for name in ["esp-raw.wav", "mac.wav", "uart.log"]:
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != meta["sha256"][name]:
            raise ValueError(f"Hash mismatch in {folder / name}")
    esp, mac = audio(folder / "esp-raw.wav"), audio(folder / "mac.wav")
    lag, corr = alignment(esp, mac)
    log = (folder / "uart.log").read_text()
    rows = []
    for match in re.finditer(
        r"AUTOFRUIT id=(\d+) state=accepted class=(\d+) taps=(\d+) .*? p=([\d.,]+)", log
    ):
        sid, label, count, p = match.groups()
        onsets = [t["onset"] for t in meta["taps"] if t["session_id"] == int(sid)]
        if len(onsets) != int(count) or len(set(onsets)) != len(onsets):
            raise ValueError(f"Incomplete session {sid}")
        accepted = dict(
            (int(i) - meta["esp_first_sample"], float(s))
            for s, i in re.findall(r"AUTOGATE accepted=1 score=([-\d.]+).*? onset=(\d+)", log)
        )
        esp_stat = window_stats(esp, onsets)
        mac_stat = window_stats(mac, [i - lag for i in onsets])
        paired = esp_stat["windows"] == mac_stat["windows"] == len(onsets) and corr >= 0.5
        rows.append(
            dict(
                id=int(sid),
                fruit_id=meta["fruit_id"],
                reported=meta["label"],
                verified=meta.get("confirmed", False),
                use=meta["split"],
                taps=len(onsets),
                predicted=int(label),
                scores=list(map(float, p.split(","))),
                original_gate=sum(accepted[i] >= 0 for i in onsets),
                paired=paired,
                lag_ms=lag // 16,
                correlation=round(corr, 3),
                esp=esp_stat,
                mac=mac_stat,
            )
        )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    rows = [r for path in args.folders for r in audit(path)]
    print(json.dumps(rows, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
