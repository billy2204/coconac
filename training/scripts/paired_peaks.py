"""Find simultaneous hand taps in a single labeled dual-mic recording."""

import json
import re

import numpy as np
from scipy.signal import find_peaks, sosfilt

from scripts.analyze_field_taps import alignment, audio
from scripts.features import SOS
from scripts.prepare_field_dataset import cut, metrics, quality, read_sessions, verified


def envelope(signal):
    windows = np.lib.stride_tricks.sliding_window_view(signal, 80)[::16]
    return np.sqrt(np.mean(windows**2, axis=1) + 1.0e-12)


def extract(folder):
    meta = json.loads((folder / "fruit.json").read_text())
    log = verified(folder, meta)
    if meta["audio_errors"] or re.search(r"(?:dma_overflows|read_errors)=[1-9]", log):
        raise ValueError("DMA or Mac audio failure")
    esp, mac = [audio(folder / f) for f in ("esp-raw.wav", "mac.wav")]
    lag, corr = alignment(esp, mac)
    if corr < 0.5:
        raise ValueError(f"Microphones not synchronized ({corr:.3f})")
    xf, yf = [sosfilt(SOS, w.astype("f4")) for w in (esp, mac)]
    ex, ey = envelope(xf), envelope(yf)
    a = ex[lag // 16 : lag // 16 + len(ey)]
    common = np.sqrt(a * ey[: len(a)])
    # A continuous recording may start midway through a board ID. Keep the
    # individual UART gates but never infer a complete ID from the suffix.
    initial = re.search(r"AUTO next=(\d+) count=([1-6]) ", log.splitlines()[0])
    if initial and meta.get("protocol") == "continuous":
        sid = initial[1]
        log = re.sub(
            rf"^.*?AUTOFRUIT id={sid} state=(?:accepted|uncertain) .*$",
            "",
            log,
            count=1,
            flags=re.MULTILINE,
        )
    board = read_sessions(log, meta["esp_first_sample"])
    peaks = find_peaks(
        common, distance=410, height=max(np.median(common) * 10, np.max(common) * 0.12)
    )[0]
    events = []
    for k in peaks:
        if k < 850 or k + 200 >= len(common):
            continue
        p = k + lag // 16
        p += int(np.argmax(ex[p - 10 : p + 11])) - 10
        j = k + int(np.argmax(ey[k - 12 : k + 13])) - 12
        if abs(p - j - lag // 16) > 12:
            continue
        if any(
            e[t]
            < max(
                6 * np.median(e),
                4 * np.median(e[t - 110 : t - 45]),
                2 * np.median(e[t + 95 : t + 175]),
            )
            for e, t in ((ex, p), (ey, j))
        ):
            continue
        q = p
        while p - q < 40 and ex[q - 1] >= 0.15 * ex[p]:
            q -= 1
        onset = q * 16
        match = min(board, key=lambda t: abs(t["onset"] - onset), default=None)
        if match is not None and abs(match["onset"] - onset) <= 160:
            onset = match["onset"]
        else:
            match = {}
        x, y = cut(xf, onset), cut(yf, onset - lag)
        if (
            x is None
            or y is None
            or quality(cut(esp, onset), x)
            or set(quality(cut(mac, onset - lag), y)) - {"clip"}
        ):
            continue
        # Reject long, narrowband buzzer tones, including their tails.
        power = np.abs(np.fft.rfft(x)) ** 2
        hz = np.fft.rfftfreq(3200, 1 / 16000)
        if power[hz < 1700].sum() < 0.12 * power.sum():
            continue
        events.append(
            dict(
                onset=int(onset),
                seconds=round(float(onset - lag) / 16000, 3),
                correlation=round(corr, 4),
                lag_ms=lag // 16,
                mac_clipped="clip" in quality(cut(mac, onset - lag), y),
                delta_ms=int(p - j - lag // 16),
                gate=match.get("gate"),
                counted=match.get("tap") is not None,
                **metrics(x),
            )
        )
    return events, xf, yf, lag
