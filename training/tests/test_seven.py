import numpy as np
import pytest

from scripts.train_seven import group_pairs, validate_blocks


def fixture():
    g = np.repeat(np.arange(7), 20)
    return g, np.where(g < 4, 0, 2), np.tile(np.repeat(np.arange(1, 5), 5), 7)


def test_group_disjoint():
    g, y, b = fixture()
    validate_blocks(g, y, b)
    folds = list(group_pairs(g, y))
    assert len(folds) == 12
    counts = np.zeros(len(y), int)
    for train, test in folds:
        assert not set(g[train]) & set(g[test])
        assert np.all(train ^ test)
        assert np.bincount(y[test]).tolist() == [20, 0, 20]
        counts += test
    np.testing.assert_array_equal(counts, np.where(y == 0, 3, 4))


def test_cannot_mix_old_data_or_partial_rounds():
    g, y, b = fixture()
    with pytest.raises(ValueError):
        validate_blocks(g[:-1], y[:-1], b[:-1])
    with pytest.raises(ValueError):
        validate_blocks(np.r_[g, 8], np.r_[y, 0], np.r_[b, 1])
    b[0] = 2
    with pytest.raises(ValueError):
        validate_blocks(g, y, b)


def test_two_mic_taps_and_buzzer_rejection(tmp_path):
    import hashlib
    import json

    from scipy.io import wavfile

    from scripts.paired_peaks import extract

    x = np.random.default_rng(2).normal(0, 0.0003, 72000)
    t = np.arange(1600) / 16000
    for onset, freq in [(24000, 260), (40000, 2400), (56000, 350)]:
        x[onset : onset + len(t)] += 0.18 * np.sin(2 * np.pi * freq * t) * np.exp(-50 * t)
    wavfile.write(tmp_path / "esp-raw.wav", 16000, np.int32(np.pad(x, (3200, 3200)) * 2**30) & -256)
    wavfile.write(tmp_path / "mac.wav", 16000, np.int16(x * 32767))
    log = tmp_path / "uart.log"
    log.write_text("AUTOGATE accepted=0 score=-3.10 fallback=2 onset=27200 noise=0.01\n")
    meta = dict(
        audio_errors=[],
        esp_first_sample=0,
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.iterdir()},
    )
    (tmp_path / "fruit.json").write_text(json.dumps(meta))
    events, *_ = extract(tmp_path)
    assert len(events) == 2 and events[0]["gate"] == -3.1
    assert not any(e["counted"] for e in events)
    log.write_text("changed")
    with pytest.raises(ValueError, match="checksum"):
        extract(tmp_path)


def test_scratch_ignores_held_out_samples():
    from scripts.train_seven import scratch

    g, y, b = fixture()
    train, test = next(group_pairs(g, y))
    fs = np.random.default_rng(33).normal(size=(140, 40, 20)).astype("f4")
    _, w = scratch(fs, y, train)
    fs[test] += 3
    y[test] = 2 - y[test]
    _, other = scratch(fs, y, train)
    assert w.shape == (161,) and w.dtype == np.float32
    np.testing.assert_array_equal(w, other)


def test_missing_gate_is_not_rejection():
    from scripts.diagnose_seven import reason

    assert reason(dict(counted=False, gate=None), None, 0.0) == "no_gate_record"
    assert reason(dict(counted=False, gate=-4.1), None, 0.0) == "score"
    assert reason(dict(counted=True, gate=-2.0), None, 0.0) == "counted"
    assert reason(dict(counted=False, gate=-1.0), np.ones(3200), 0.1) == "noise"
    assert reason(dict(counted=False, gate=-1.0), np.ones(3200), 0.001) == "tail"


def test_replay_rejects_mixed_block(tmp_path):
    import subprocess

    from scripts.train_seven import replay

    exe = str(tmp_path / "replay")
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O2",
            "-I../hardware/firmware/esp32s3_resume",
            "tests/firmware/replay_field.cpp",
            "-o",
            exe,
        ],
        check=True,
    )
    scores = np.tile([0.95, 0.04, 0.01], (5, 2, 1))
    fs = np.full((5, 40, 20), 100.0)
    with pytest.raises(ValueError):
        replay(exe, fs, scores, np.array([0, 0, 2, 2, 2]))
    assert replay(exe, fs, scores, np.zeros(5))["more"] == 1
