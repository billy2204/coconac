import numpy as np
import pytest

from scripts.prepare_field_dataset import (
    cut,
    identity,
    quality,
    read_sessions,
    write_features,
)


def test_identity():
    assert identity("VN-20261218-01") == identity("VN-20261218-03")
    assert identity("VN-20261218-02") != identity("VN-20261218-03")
    assert identity(None) is None


def test_window():
    x = np.arange(6400)
    assert cut(x, 159) is None
    assert cut(x, 3361) is None
    assert np.array_equal(cut(x, 3360), x[-3200:])
    assert cut(x, 160)[160] == 160


def test_event_and_abandoned_session():
    log = (
        "AUTOGATE accepted=1 score=-1.10 fallback=1 onset=10500 noise=0.001\n"
        "AUTOTAP id=6 tap=1/5 cls=2 p=0.0,0.1,0.9\n"
        "AUTOFRUIT id=6 state=accepted class=2 taps=1 conflict=0 agreement=1 p=0,0,1\n"
        "AUTOGATE accepted=1 score=-1.1 fallback=1 onset=20100 noise=0.001\n"
        "AUTOTAP id=7 tap=1/5 cls=2 p=0.0,0.1,0.9\n"
    )
    rows = read_sessions(log, 100)
    assert [(r["onset"], r["kind"]) for r in rows] == [(10400, "accepted"), (20000, "incomplete")]
    with pytest.raises(ValueError):
        read_sessions(log.replace("taps=1", "taps=2"), 100)


def test_empty_features_and_silence(tmp_path):
    assert "silence" in quality(np.zeros(3200), np.zeros(3200))
    write_features(tmp_path / "empty.npz", [], [], [])
    with np.load(tmp_path / "empty.npz", allow_pickle=False) as z:
        assert z["logmel"].shape == (0, 40, 20)


def test_build_with_exclusion_and_same_fruit(tmp_path):
    import hashlib
    import json
    import zlib

    from scipy.io import wavfile

    from scripts.prepare_field_dataset import prepare

    root = tmp_path / "raw"
    for n in (1, 3):
        folder = root / str(n)
        folder.mkdir(parents=True)
        x = np.random.default_rng(n).normal(0, 0.001, 24000)
        x[3200:4800] += 0.15 * np.sin(np.arange(1600) * 0.14)
        esp = np.int32(np.pad(x, (1600, 1600)) * 2**30) & -256
        wavfile.write(folder / "esp-raw.wav", 16000, esp)
        wavfile.write(folder / "mac.wav", 16000, np.int16(x * 32767))
        (folder / "uart.log").write_text(
            "AUTOGATE accepted=1 score=-1.1 fallback=1 onset=4900 noise=0.001\n"
            "AUTOTAP id=1 tap=1/5 cls=2 p=0.0,0.1,0.9\n"
            "AUTOFRUIT id=1 state=accepted class=2 taps=1 conflict=0 p=0,0,1\n"
        )
        meta = dict(
            fruit_id=f"VN-20261218-0{n}",
            label="overmature",
            verification="user_reported",
            split="exclude" if n == 1 else "development_only",
            esp_first_sample=100,
            crc32=f"{zlib.crc32(esp.tobytes()):08x}",
            taps=[dict(onset=4800, session_id=1)],
            sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()},
        )
        (folder / "fruit.json").write_text(json.dumps(meta))
    prepare(root, tmp_path / "out")
    for mic in ("esp", "mac"):
        for split in ("development", "review"):
            with np.load(tmp_path / "out" / f"{mic}_{split}.npz", allow_pickle=False) as z:
                assert z["group"].tolist() == ["VN-20261218-03"]
                assert not z["confirmed"].any()
                assert z["logmel"].shape == (1, 40, 20)
    (folder / "mac.wav").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="checksum mismatch"):
        prepare(root, tmp_path / "recheck")
