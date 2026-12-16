"""Loopback audio monitor for CoCo. Use Safari on the same computer."""
import argparse
import asyncio
import json
import ipaddress
import os
from pathlib import Path
import struct
import sys
import time
import wave

from aiohttp import web, ClientSession, ClientTimeout, WSMsgType
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument("--host",default="coco-mic-78c8.local")
parser.add_argument("--key",type=Path,default=HERE/"monitor.json")
parser.add_argument("--check",action="store_true")
parser.add_argument("--samples",type=Path,default=Path.home()/"Documents/CoCo-mic-recordings")
args=parser.parse_args()
cipher=AESGCM(bytes.fromhex(json.loads(args.key.read_text())["key"]))
busy=asyncio.Lock()
sources={f.name: f/"capture.wav" for f in sorted(args.samples.glob("*")) if (f/"capture.wav").exists()}


async def packet(board):
    reply=await asyncio.wait_for(board.receive(),timeout=4)
    if reply.type!=WSMsgType.BINARY:
        raise ConnectionError("Missing binary data")
    raw=reply.data
    return cipher.decrypt(raw[:12],raw[12:],None)


def remember(info):
    # Only cache an address supplied by the authenticated, pinned board.
    try:
        ip=ipaddress.ip_address(info["ip"])
        if not ip.is_private or ip.is_loopback or ip.version!=4:
            return
        path=args.key.parent/"monitor-address.json"
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as stream:
            json.dump(dict(device=info["device"],host=str(ip)),stream)
    except (KeyError,ValueError,OSError):
        pass


async def connect_board(client):
    hosts=[args.host]
    if args.host=="coco-mic-78c8.local":
        try:
            saved=json.loads((args.key.parent/"monitor-address.json").read_text())
            ip=ipaddress.ip_address(saved["host"])
            if saved["device"]=="c878e48fcba4" and ip.version==4 and ip.is_private and not ip.is_loopback:
                hosts.insert(0,str(ip))
        except (OSError,KeyError,ValueError):
            pass
    last=None
    for host in dict.fromkeys(hosts):
        board=None
        try:
            board=await asyncio.wait_for(client.ws_connect(f"http://{host}:8788/monitor",max_msg_size=8192),4)
            await board.send_bytes(b"?")
            challenge=await packet(board)
            if len(challenge)!=16 or challenge[:1]!=b"Q":
                raise ValueError("Unexpected challenge")
            iv=os.urandom(12)
            await board.send_bytes(iv+cipher.encrypt(iv,b"C"+challenge[1:],None))
            info=json.loads(await packet(board))
            if info["device"]!="c878e48fcba4" or not info["mic"]:
                raise RuntimeError("Board identity or mic")
            remember(info)
            return board,info
        except Exception as exc:
            last=exc
            if board is not None:
                await board.close()
    raise ConnectionError("Cannot authenticate or reach CoCoNac") from last


async def live(send,limit=0):
    async with ClientSession(timeout=ClientTimeout(total=6,sock_connect=3)) as client:
        board,info=await connect_board(client)
        try:
            await send(info)
            pos=None
            count=gaps=0
            start=time.monotonic()
            while not limit or count<limit:
                await board.send_bytes(b"N")
                raw=await packet(board)
                if len(raw)!=6416:raise ValueError("Block length")
                cursor,errors,overflows=struct.unpack_from("<QII",raw)
                if pos is not None and cursor!=pos:gaps+=1
                pos=cursor+1600
                count+=1
                if count==1 or count%25==0:
                    await send(dict(errors=errors,overflows=overflows,gaps=gaps,blocks=count))
                await send(raw[16:])
            print("frames",count*1600,"gaps",gaps,"seconds",round(time.monotonic()-start,2))
        finally:
            await board.close()


async def quiet_record(send):
    """Collect one timed recording in the board's PSRAM, then fetch it on LAN."""
    async def request(board, op):
        await board.send_bytes(op)
        return json.loads(await packet(board))

    async with ClientSession(timeout=ClientTimeout(total=6,sock_connect=3)) as client:
        board,info=await connect_board(client)
        try:
            if info.get("release",0)<2026121703:
                raise ValueError("LAN recording unavailable")
            before=await request(board,b"D")
            if before["sample_rate"]!=16000:
                raise ValueError("Mic rate")
            armed=await request(board,b"Z")
            if not armed["ok"] or armed["frames"]!=240000:
                raise RuntimeError("Board busy")
        finally:
            await board.close()
        await send(info)
        await send(dict(phase="armed"))
        await asyncio.sleep(armed["starts_in_ms"]/1000)
        for seconds in range(15,0,-1):
            await send(dict(phase="recording",seconds=seconds))
            await asyncio.sleep(1)
        await send(dict(phase="retrieving"))
        deadline=time.monotonic()+40
        while True:
            try:
                board,after=await connect_board(client)
                break
            except ConnectionError:
                if time.monotonic()>=deadline:
                    raise
                await asyncio.sleep(1)
        try:
            meta=await request(board,b"q")
            if (after["release"]!=info["release"] or meta["phase"]!=3 or
                not meta["valid"] or meta["frames"]!=armed["frames"] or
                meta["first"]<before["samples"] or
                any(meta[k]!=before[k] for k in ("errors","overflows"))):
                raise ValueError("Invalid recording")
            for at in range(0,meta["frames"],1600):
                await board.send_bytes(b"V"+struct.pack("<I",at))
                raw=await packet(board)
                if len(raw)!=6416 or struct.unpack_from("<QII",raw)!=(
                        meta["first"]+at,meta["errors"],meta["overflows"]):
                    raise ValueError("Discontinuous recording")
                await send(raw[16:])
        finally:
            await board.close()


async def replay(path,send):
    with wave.open(str(path),"rb") as src:
        if src.getparams()[:3]!=(1,2,16000):raise ValueError("Unsupported recording")
        await send(dict(replay=True))
        deadline=time.monotonic()
        while data:=src.readframes(640):
            samples=[v[0]*256 for v in struct.iter_unpack("<h",data)]
            await send(struct.pack(f"<{len(samples)}i",*samples))
            deadline+=len(samples)/16000
            await asyncio.sleep(max(0,deadline-time.monotonic()))
        await send(dict(done=True))


@web.middleware
async def local(request,handler):
    if request.host not in {"localhost:8792","127.0.0.1:8792"}:raise web.HTTPForbidden()
    if request.path=="/ws" and request.headers.get("Origin")!="http://"+request.host:
        raise web.HTTPForbidden()
    return await handler(request)


async def index(request):
    return web.Response(text=(HERE/"monitor.html").read_text(),content_type="text/html",
                        headers={"Cache-Control":"no-store","X-Frame-Options":"DENY"})


async def websocket(request):
    ws=web.WebSocketResponse(max_msg_size=512,heartbeat=10)
    await ws.prepare(request)
    async def send(payload):
        if ws.closed:raise ConnectionError()
        if isinstance(payload,dict):await ws.send_json(payload)
        else:await ws.send_bytes(payload)
    async def stream():
        try:
            source=request.query.get("source","live")
            if source in ("live","quiet"):
                if busy.locked():
                    await send(dict(error="Một tab khác đang nghe trực tiếp."));return
                async with busy:
                    if source=="quiet":await quiet_record(send)
                    else:await live(send)
            elif source in sources:await replay(sources[source],send)
            else:await send(dict(error="Bản thu không có sẵn."))
        except Exception as exc:
            print(type(exc).__name__,str(exc),file=sys.stderr,flush=True)
            if not ws.closed:await send(dict(error="Không nhận được âm thanh. Kiểm tra nguồn và Wi-Fi của ESP32."))
        finally:
            if not ws.closed:await ws.close()
    task=asyncio.create_task(stream())
    try:
        async for _ in ws:break
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    return ws


async def check(payload):
    if isinstance(payload,dict):print(payload,flush=True)


async def clips(request):
    return web.json_response(list(sources))


if __name__=="__main__":
    if args.check:
        asyncio.run(live(check,125))
    else:
        app=web.Application(middlewares=[local])
        app.add_routes([web.get("/",index),web.get("/ws",websocket),web.get("/clips",clips)])
        web.run_app(app,host="127.0.0.1",port=8792,access_log=None)
