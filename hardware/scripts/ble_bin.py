"""Send one unmodified ESP32-S3 application over CoCoNac SMP. No Wi-Fi."""
import argparse
import asyncio
import plistlib
import re
import struct
from pathlib import Path

import cbor2
from bleak import BleakClient
from cryptography.hazmat.primitives import serialization
if __package__:
    from . import ble_update as ota, ota_sign
else:
    import ble_update as ota, ota_sign

SMP = "da2e7828-fbce-4e01-ae9e-261174997c48"
PLIST = Path.home()/"Library/LaunchAgents/vn.coconac.ble-ota.plist"


def target():
    args = plistlib.loads(PLIST.read_bytes())["ProgramArguments"]
    return args[args.index("--peripheral")+1], ota.base_mac(args[args.index("--mac")+1])


def authorize(app):
    # Authorize only an explicit local file, never auto-sign an inbox.
    if len(app)>ota.SLOT or not app.startswith(b"\xe9"):
        raise ota.Refused("Expected an ESP32-S3 app .bin, not a merged image or OTA package")
    versions = set(re.findall(rb"COCO-S3-OTA:([0-9]{10})\x00",app))
    if len(versions)!=1:
        raise ota.Refused("Missing or ambiguous CoCoNac release")
    release = int(versions.pop())
    if ota_sign.KEY.stat().st_mode & 0o077:
        raise PermissionError("Expected private signing key with mode 600")
    key = serialization.load_pem_private_key(ota_sign.KEY.read_bytes(),None)
    signed = ota_sign.sign(key,app,release)
    ota.verify(signed)
    return release,signed[:128]


class Link:
    def __init__(self,client):
        self.client = client
        self.seq = 0
        self.rx = asyncio.Queue()
        self.buf = bytearray()

    def receive(self,_,data):
        self.buf.extend(data)
        while len(self.buf)>=8:
            n = 8+int.from_bytes(self.buf[2:4],"big")
            if n>1100:
                self.buf.clear()
                return
            if n>len(self.buf):
                return
            self.rx.put_nowait(bytes(self.buf[:n]))
            del self.buf[:n]

    async def request(self,body=None,timeout=8):
        ch = self.client.services.get_characteristic(SMP)
        limit = min(244,ch.max_write_without_response_size)
        payload = cbor2.dumps(body or {})
        op,cmd = (0,0) if body is None else (2,1)
        self.seq = (self.seq+1)&255
        frame = struct.pack(">BBHHBB",op,0,len(payload),1,self.seq,cmd)+payload
        if len(frame)>1100:
            raise ValueError("SMP frame too large")
        for pos in range(0,len(frame),limit):
            await self.client.write_gatt_char(ch,frame[pos:pos+limit],response=False)
            if (pos//limit)%5==4:
                await asyncio.sleep(.012)
        async with asyncio.timeout(timeout):
            while True:
                data = await self.rx.get()
                if data[:2]==bytes([op+1,0]) and data[4:8]==frame[4:8]:
                    return cbor2.loads(data[8:])


async def send(client,app,auth):
    link = Link(client)
    await client.start_notify(SMP,link.receive)
    mtu = client.services.get_characteristic(SMP).max_write_without_response_size
    off = failures = 0
    last = -1
    while off<len(app):
        count = min(960,max(200,5*mtu-40)) if off else 160
        chunk = app[off:off+count]
        body = dict(image=0,off=off,data=chunk)
        if not off:
            body.update(len=len(app),auth=auth)
        answer = await link.request(body,timeout=40 if off+len(chunk)==len(app) else 6)
        if answer.get("rc",0):
            raise ota.Refused(f"SMP refused upload, rc={answer['rc']}")
        ack = answer["off"]
        if not 0<=ack<=len(app) or (off and ack>off+len(chunk)):
            raise ota.Refused("Unexpected board offset")
        failures = failures+1 if ack<=off else 0
        if failures>3:
            raise ConnectionError("Stopped advancing")
        off = ack
        pct = 100*off//len(app)
        if pct//10!=last:
            print(f"SMP {pct}% ({off}/{len(app)})",flush=True)
            last = pct//10


async def update(path,peripheral,mac):
    app=path.read_bytes()
    release,auth=authorize(app)
    previous=None
    for attempt in range(5):
        try:
            async with BleakClient(await ota.find(peripheral),timeout=12) as client:
                state=await ota.read(client,mac)
                print(f"CoCoNac {state.release}, app{state.slot}, healthy={state.healthy}",flush=True)
                if state.release==release:
                    if state.slot==previous:
                        raise ota.Refused("Slot did not change")
                    return release
                if state.release>release:
                    raise ota.Refused("Downgrade refused")
                if not client.services.get_characteristic(SMP):
                    raise ota.Refused("Install the signed transition release before direct .bin")
                previous=state.slot
                if state.phase in (ota.IDLE,ota.RECEIVE):
                    await send(client,app,auth)
        except ota.Refused:
            raise
        except Exception as exc:
            print(f"BLE attempt {attempt+1}: {type(exc).__name__} {exc}",flush=True)
        await asyncio.sleep(6)
    raise ConnectionError("New firmware not confirmed")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--peripheral")
    parser.add_argument("--mac")
    args=parser.parse_args()
    if bool(args.peripheral)!=bool(args.mac):
        parser.error("Supply both --peripheral and --mac or use the installed Mac profile")
    address,mac=(args.peripheral,ota.base_mac(args.mac)) if args.mac else target()
    if len(mac)!=6:
        parser.error("Bad base MAC")
    print("BLE VERIFIED",asyncio.run(update(args.file,address,mac)))
