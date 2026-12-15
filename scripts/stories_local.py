"""Loopback UI for an ESP32-S3. Use --wifi when connected to the board AP.
USB mode only sends prompts to a board already in chat mode. No model on host.
"""

import argparse
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import threading
import time

lock = threading.Lock()


def via_wifi(prompt):
    client = http.client.HTTPConnection("192.168.4.1", timeout=20)
    try:
        client.request(
            "POST",
            "/generate",
            prompt,
            {"X-CoCo-LM": "1", "Content-Type": "text/plain"},
        )
        r = client.getresponse()
        if r.status != 200:
            raise OSError("ESP32 unavailable")
        yield from frames(r)
    finally:
        client.close()


def on_board_network():
    # Route lookup only. Never send a prompt to an unrecognized Wi-Fi router.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.4.1", 80))
            if not s.getsockname()[0].startswith("192.168.4."):
                return False
        client = http.client.HTTPConnection("192.168.4.1", timeout=1)
        try:
            client.request("GET", "/")
            r = client.getresponse()
            return r.status == 200 and r.read(len(page) + 1) == page
        finally:
            client.close()
    except (OSError, http.client.HTTPException):
        return False


def transport(prompt):
    if on_board_network():
        yield from via_wifi(prompt)
    elif args.wifi:
        raise OSError("Join CoCo Wi-Fi")
    else:
        yield from via_usb(prompt)


def via_usb(prompt):
    import serial
    import serial.tools.list_ports

    ports = [
        p.device
        for p in serial.tools.list_ports.comports()
        if (p.serial_number or "").upper() == "A4:CB:8F:E4:78:C8"
        and (p.vid, p.pid) == (0x303A, 0x1001)
    ]
    if len(ports) != 1:
        raise OSError("Board unavailable")
    with serial.Serial(ports[0], 115200, timeout=12, write_timeout=2) as dev:
        dev.reset_input_buffer()
        dev.write(b"LM INFO\n")
        if not dev.readline().startswith(b"LM READY CoCo-Chat"):
            raise OSError("Start LM mode")
        dev.write(b"LM GEN " + prompt + b"\n")
        yield from frames(dev)


def frames(stream):
    deadline = time.monotonic() + 62
    for _ in range(61):
        line = stream.readline(128)
        if (
            time.monotonic() > deadline
            or not line.endswith(b"\n")
            or line[:1] not in (b"T", b"D", b"P", b"R")
        ):
            raise OSError("Bad frame")
        yield line
        if line.startswith(b"D"):
            return


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def authorized(self):
        hosts = ("127.0.0.1", "localhost")
        host = self.headers.get("Host")
        return (
            host in {f"{h}:{self.server.server_port}" for h in hosts}
            and self.headers.get("Origin", "http://" + host) == "http://" + host
        )

    def do_GET(self):
        if self.path.split("?", 1)[0] != "/" or not self.authorized():
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        if (
            self.path != "/generate"
            or not self.authorized()
            or self.headers.get("X-CoCo-LM") != "1"
        ):
            return self.send_error(403)
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or len(size) > 3 or not 1 <= int(size) <= 180:
            return self.send_error(400)
        self.connection.settimeout(5)
        data = self.rfile.read(int(size))
        if (
            len(data) != int(size)
            or not data.strip()
            or any(c < 32 or c == 127 for c in data)
        ):
            return self.send_error(400)
        if len(data) > 160 and not (data.startswith((b"C", b"K")) and data[17:18] == b":"):
            return self.send_error(400)
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return self.send_error(400)
        if not lock.acquire(blocking=False):
            return self.send_error(409)
        started = False
        try:
            for line in transport(data):
                if not started:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    started = True
                self.wfile.write(line)
                self.wfile.flush()
        except (OSError, http.client.HTTPException):
            if not started:
                self.send_error(503)
        finally:
            lock.release()


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--wifi", action="store_true")
    arg.add_argument("--port", type=int, default=8791)
    arg.add_argument(
        "--page",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "firmware/esp32s3_resume/stories_page.h",
    )
    args = arg.parse_args()
    page = args.page.read_bytes().split(b'R"STORY(', 1)[1].split(b')STORY"', 1)[0]
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.serve_forever()
