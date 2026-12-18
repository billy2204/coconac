"""Select the two audio inputs and check firmware state before recording."""

import re
import time
from contextlib import contextmanager


def fields(line):
    return dict(word.split("=", 1) for word in line.split() if "=" in word)


def command(port, cmd, prefix):
    port.write((cmd + "\n").encode())
    end = time.monotonic() + 5
    while time.monotonic() < end:
        line = port.readline().decode(errors="replace").strip()
        if line.startswith(prefix):
            return line
        if line.startswith("ERR "):
            raise RuntimeError(line)
    raise TimeoutError(cmd)


def input_device(name):
    import sounddevice as sd

    if name is None:
        device = sd.default.device[0]
        if device < 0:
            raise ValueError("No default audio input")
    else:
        choices = [
            i
            for i, d in enumerate(sd.query_devices())
            if d["name"] == name and d["max_input_channels"] > 0
        ]
        if len(choices) != 1:
            raise ValueError(
                "Select one input using --mic. List devices with python -m sounddevice"
            )
        device = choices[0]
    info = sd.query_devices(device, "input")
    sd.check_input_settings(
        device=device, channels=1, dtype="float32", samplerate=info["default_samplerate"]
    )
    return device


def check_board(port, mac):
    port.reset_input_buffer()
    info = fields(command(port, "INFO", "INFO "))
    if info.get("efuse_mac_raw", "").lower() != bytes.fromhex(mac.replace(":", ""))[::-1].hex():
        raise RuntimeError("Unexpected ESP32-S3")
    if info.get("ready") != "1" or info.get("mic") != "i2s_running":
        raise RuntimeError("ESP32-S3 microphone is not ready")
    ota = command(port, "OTA INFO", "OTA ")
    state = fields(ota)
    if state.get("pending") != "0" or state.get("active") not in (
        ("0", None) if state.get("wifi") == "off" else ("0",)
    ):
        raise RuntimeError("Board not in measurement mode")
    return ota


@contextmanager
def board(mac):
    import serial
    from serial.tools.list_ports import comports

    if not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", mac):
        raise ValueError("Expected ESP32-S3 MAC in xx:xx:xx:xx:xx:xx format")
    ports = [
        p for p in comports() if p.vid == 0x303A and (p.serial_number or "").lower() == mac.lower()
    ]
    if len(ports) != 1:
        raise RuntimeError("No unique USB device matches the supplied ESP32-S3 MAC")
    port = serial.Serial(baudrate=115200, timeout=0.12, write_timeout=2, exclusive=True)
    port.dtr, port.rts, port.port = True, False, ports[0].device
    with port:
        yield port, check_board(port, mac)
