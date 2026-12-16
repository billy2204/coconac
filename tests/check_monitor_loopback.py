"""Local integration check, no ESP32 or personal keys required.
Run with Python, aiohttp and cryptography on a host with ports 8788 and 8792 free.
"""
import asyncio
import json
import os
from pathlib import Path
import struct
import sys
import tempfile

from aiohttp import web, ClientSession, WSServerHandshakeError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


async def main():
    key = os.urandom(32)
    aes = AESGCM(key)

    async def board(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        async def send(data):
            iv = os.urandom(12)
            await ws.send_bytes(iv + aes.encrypt(iv, data, None))

        nonce = os.urandom(15)
        assert await ws.receive_bytes() == b"?"
        await send(b"Q" + nonce)
        proof = await ws.receive_bytes()
        assert aes.decrypt(proof[:12], proof[12:], None) == b"C" + nonce
        await send(b'{"device":"c878e48fcba4","mic":1,"pair":1}')
        for i in range(25):
            assert await ws.receive_bytes() == b"N"
            # Deliberately skip one block to exercise continuity metrics.
            await send(struct.pack("<QII1600i", (i + (i >= 12))*1600, 0, 0, *([-8388608,8388607]*800)))
        assert await ws.receive_bytes() == b"N"
        await ws.send_bytes(os.urandom(6444))  # corrupt tag must not play
        await ws.close()
        return ws

    app = web.Application()
    app.router.add_get("/monitor", board)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 8788).start()
    try:
        with tempfile.TemporaryDirectory() as temp:
            cfg = Path(temp)/"monitor.json"
            cfg.write_text(json.dumps(dict(key=key.hex())))
            proc = await asyncio.create_subprocess_exec(
                sys.executable, str(Path(__file__).resolve().parents[1]/"scripts/monitor_local.py"),
                "--host", "127.0.0.1", "--key", str(cfg), "--samples", temp)
            try:
                async with ClientSession() as client:
                    url = "http://127.0.0.1:8792"
                    for _ in range(60):
                        if proc.returncode is not None:
                            raise RuntimeError("Monitor did not start")
                        try:
                            async with client.get(url+"/clips") as res:
                                assert await res.json() == []
                                break
                        except OSError:
                            await asyncio.sleep(.05)
                    try:
                        await client.ws_connect(url+"/ws", origin="https://example.com")
                    except WSServerHandshakeError as exc:
                        assert exc.status == 403
                    else:
                        raise AssertionError("Foreign origin accepted")
                    async with client.ws_connect(url+"/ws",origin=url) as ws:
                        assert (await ws.receive_json())["pair"] == 1
                        for i in range(25):
                            if i in (0,24):
                                stats = await ws.receive_json()
                                assert stats["gaps"] == int(i==24)
                            assert await ws.receive_bytes() == struct.pack("<ii",-8388608,8388607)*800
                        assert "error" in await ws.receive_json()
            finally:
                if proc.returncode is None:
                    proc.terminate()
                await proc.wait()
    finally:
        await runner.cleanup()
    print("PASS auth, PCM24, gap detection, corrupt tag, origin")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 12))
