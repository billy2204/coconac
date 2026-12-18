import zlib
from io import BytesIO, StringIO
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

from scripts.mic_device import check_board
from scripts.record_field_series import snapshot
from scripts.train_cnn import split_by_fruit
from scripts.train_seven import load_observed


class Port(BytesIO):
    def write(self, data):
        self.cmd = data

    def reset_input_buffer(self):
        pass


def status(ota):
    return Port(b"INFO efuse_mac_raw=060504030201 ready=1 mic=i2s_running\nOTA " + ota + b"\n")


@pytest.mark.parametrize("ota", [b"wifi=off slot=app0 pending=0", b"slot=app1 pending=0 active=0"])
def test_recordable_state(ota):
    assert check_board(status(ota), "01:02:03:04:05:06").endswith(ota.decode())


@pytest.mark.parametrize("ota", [b"wifi=off pending=1", b"pending=0 active=1", b"pending=0"])
def test_unavailable_state(ota):
    with pytest.raises(RuntimeError, match="measurement mode"):
        check_board(status(ota), "01:02:03:04:05:06")


def test_snapshot(tmp_path):
    pcm = np.arange(320, dtype="<i4") << 8
    data = pcm.tobytes()
    header = f"AUDIO format=s32le rate=16000 payload_bits=24 shift=8 frames=320 first=51 bytes=1280 crc={zlib.crc32(data):08x}\n".encode()
    port = Port(header + data + b"\nAUDIO_DONE sent=1280 expected=1280\n")
    wav = tmp_path / "mic.wav"
    assert snapshot(port, wav, 20, StringIO()) == 51
    assert port.cmd == b"MIC READ 20\n"
    rate, samples = wavfile.read(wav)
    assert rate == 16000
    np.testing.assert_array_equal(pcm, samples)
    with pytest.raises(ValueError, match="CRC"):
        snapshot(Port(header + bytes(1280)), tmp_path / "invalid.wav", 20, StringIO())


def test_original_data_only():
    rows, x = load_observed(Path(__file__).resolve().parents[2] / "datasets/coconut27/source")
    assert x.shape == (140, 40, 20)
    g = np.array([r["group"] for r in rows])
    y = np.array([r["label"] for r in rows])
    cls, targets, train, val = split_by_fruit(g, y, 42)
    assert cls.tolist() == [0, 2] and np.array_equal(cls[targets], y)
    assert not set(g[train]) & set(g[val])
    assert val.sum() == 40 and train.sum() == 100
