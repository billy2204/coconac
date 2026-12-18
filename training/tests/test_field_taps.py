import hashlib
import json

import numpy as np
import pytest
from scipy.io import wavfile

from scripts.analyze_field_taps import alignment, audit, window_stats


def test_paired_capture(tmp_path):
    y = np.zeros(48000)
    starts = np.arange(4000, 44000, 8000)
    for start in starts:
        y[start : start + 1600] = np.sin(2 * np.pi * 200 * np.arange(1600) / 16000)
    esp = np.pad(y, (6400, 8000))
    lag, corr = alignment(esp, y)
    assert lag == 6400 and corr > 0.99
    assert window_stats(esp, starts + lag)["peak_hz"] == [200] * 5
    wavfile.write(tmp_path / "esp-raw.wav", 16000, (esp * 2**29).astype("i4"))
    wavfile.write(tmp_path / "mac.wav", 16000, (y * 20000).astype("i2"))
    log = "".join(
        f"AUTOGATE accepted=1 score=-1.0 fallback=1 onset={j + lag + 123}\n" for j in starts
    )
    log += "AUTOFRUIT id=9 state=accepted class=2 taps=5 conflict=0 p=0.01,0.01,0.98 supported=5\n"
    (tmp_path / "uart.log").write_text(log)
    data = dict(
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.iterdir()},
        fruit_id="fruit1",
        esp_first_sample=123,
        label="premature",
        split="development_only",
        taps=[dict(session_id=9, onset=int(i + lag)) for i in starts],
    )
    (tmp_path / "fruit.json").write_text(json.dumps(data))
    (row,) = audit(tmp_path)
    assert row["paired"] and row["original_gate"] == 0 and row["id"] == 9
    assert not row["verified"] and row["reported"] == "premature" and row["predicted"] == 2
    (tmp_path / "uart.log").write_text("corrupt")
    with pytest.raises(ValueError, match="Hash mismatch"):
        audit(tmp_path)


def test_silent_alignment():
    with pytest.raises(ValueError):
        alignment(np.zeros(32000), np.zeros(16000))
