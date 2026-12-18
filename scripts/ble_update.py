"""CoCoNac signed OTA sender. Only BLE is used. No access to signing keys."""
import argparse
import asyncio
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import struct
import sys
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

PRODUCT = '4fafc201-1fb5-459e-8fcc-c5c9c331914b'
SERVICE = '93fc2100-77c9-4ed8-929b-0043434e4143'
STATUS = '93fc2101-77c9-4ed8-929b-0043434e4143'
UPLOAD = '93fc2102-77c9-4ed8-929b-0043434e4143'
KEY = Path(__file__).resolve().parents[1]/'firmware/esp32s3_resume/ota_public.h'
SLOT = 3*1024*1024
IDLE, HEADER, CHECK, RECEIVE, COMPLETE, FLASH, REBOOT = range(7)


class Refused(Exception):
    """A permanent package or target mismatch. Never try a different transport."""


def verify(package, header=KEY):
    if not 65536+128 <= len(package) <= SLOT+128:
        raise Refused('Package size outside app slot')
    magic, release, size, digest, n = struct.unpack_from('<8sII32sB', package)
    if magic!=b'COCOS3V1' or not 8<=n<=72 or any(package[49+n:128]):
        raise Refused('Invalid signed header')
    der = bytes(map(int, header.read_text().split('{')[1].split('}')[0].split(',')))
    key = serialization.load_der_public_key(der)
    key.verify(package[49:49+n],package[:48],ec.ECDSA(hashes.SHA256()))
    app = package[128:]
    if (len(app)!=size or digest!=hashlib.sha256(app).digest() or
            app[0]!=0xe9 or app[12:14]!=b'\x09\0' or app[23]!=1 or
            hashlib.sha256(app[:-32]).digest()!=app[-32:]):
        raise Refused('Invalid ESP32-S3 image')
    tags = [f'COCO-S3-OTA:{release}', SERVICE, STATUS, UPLOAD, PRODUCT]
    if any(tag.encode()+b'\0' not in app for tag in tags) or b'/update\0' in app:
        raise Refused('Expected a BLE-only CoCoNac release')
    return release


@dataclass(frozen=True)
class Status:
    version: int
    phase: int
    error: int
    healthy: int
    release: int
    received: int
    total: int
    mac: bytes
    slot: int
    pending: int


async def read(client, mac):
    raw = await asyncio.wait_for(client.read_gatt_char(STATUS),6)
    if len(raw)!=24:
        raise Refused('Invalid BLE status length')
    s = Status(*struct.unpack('<BBBBIII6sBB',raw))
    if s.version!=1 or s.mac!=mac or s.slot not in (0,1) or s.phase>REBOOT:
        raise Refused('Unexpected board or protocol')
    if not s.healthy or s.pending:
        raise ConnectionError('Waiting for device health check')
    return s


async def connected_mac_device(peripheral):
    # Passing a UUID string to Bleak 3 on macOS starts a second scan. An
    # already connected ESP32 may have stopped advertising altogether.
    from CoreBluetooth import CBUUID
    from bleak.backends.corebluetooth.CentralManagerDelegate import CentralManagerDelegate
    from bleak.backends.device import BLEDevice

    manager = CentralManagerDelegate()
    await asyncio.wait_for(manager.did_update_state_event.wait(), 5)
    cb = manager.central_manager
    devices = cb.retrieveConnectedPeripheralsWithServices_([CBUUID.UUIDWithString_(PRODUCT)])
    for device in devices:
        if str(device.identifier().UUIDString()).upper() == peripheral.upper():
            return BLEDevice(peripheral, device.name(), (device, manager))
    return None


async def find(peripheral):
    from bleak import BleakScanner
    if sys.platform == 'darwin':
        try:
            cached = await connected_mac_device(peripheral)
            if cached is not None:
                return cached
        except (ImportError, AttributeError, TypeError, asyncio.TimeoutError):
            pass  # Older Bleak versions can still scan for the pinned board.
    d = await BleakScanner.find_device_by_filter(
        lambda d,a: d.address.upper()==peripheral.upper() and PRODUCT in a.service_uuids,
        timeout=9)
    if not d and sys.platform=='darwin':
        return peripheral
    if not d:
        raise ConnectionError('Paired CoCoNac not advertising')
    return d


def check_error(s):
    if s.phase==IDLE and s.error:
        if s.error in (1,2):
            raise ConnectionError('Transfer interrupted or measurement busy')
        raise Refused(f'Board rejected package, code {s.error}')


async def send(client, mac, package):
    char = client.services.get_characteristic(UPLOAD)
    if char is None:
        raise Refused('Missing BLE OTA data characteristic')
    limit = min(char.max_write_without_response_size,244)-4
    if limit < 16:
        raise Refused('Invalid BLE write size')
    async def write(offset, end, confirm):
        packet = struct.pack('<I',offset)+package[offset:end]
        await asyncio.wait_for(client.write_gatt_char(char, packet, response=confirm),6)
    for offset in range(0,128,limit):
        await write(offset,min(offset+limit,128),True)
    deadline = time.monotonic()+7
    while True:
        s = await read(client, mac)
        check_error(s)
        if s.phase==RECEIVE and s.received==128 and s.total==len(package):
            break
        if time.monotonic()>deadline:
            raise ConnectionError('No signed header acknowledgement')
        await asyncio.sleep(.12)
    offset, failures, last = 128, 0, -1
    started = time.monotonic()
    while offset<len(package):
        end = min(offset+limit*32, len(package))
        for pos in range(offset,end,limit):
            await write(pos,min(pos+limit,end),False)
            # CoreBluetooth queues unacknowledged writes. Bound each burst by an ACK.
            if (pos-offset)//limit%6==5:
                await asyncio.sleep(.006)
        s = await read(client,mac)
        check_error(s)
        if s.phase not in (RECEIVE, COMPLETE, FLASH, REBOOT) or not offset<=s.received<=end:
            raise ConnectionError('Invalid offset acknowledgement')
        failures = failures+1 if s.received==offset else 0
        if failures>5 or time.monotonic()-started>600:
            raise ConnectionError('No progress')
        offset = s.received
        percent = 100*offset//len(package)
        if percent//10!=last:
            print(f'BLE {percent}% ({offset} bytes, {time.monotonic()-started:.1f}s)',flush=True)
            last=percent//10
    for _ in range(100):
        if s.phase==REBOOT or not client.is_connected:
            return
        await asyncio.sleep(.35)
        s = await read(client,mac)
        check_error(s)
    raise ConnectionError('Timeout during flash verification')


async def update(package, peripheral, mac, attempts=5):
    from bleak import BleakClient
    release=verify(package)
    previous=None
    for attempt in range(attempts):
        try:
            async with BleakClient(await find(peripheral),timeout=12) as client:
                if not client.services.get_service(SERVICE):
                    raise Refused('Installed firmware has no BLE OTA receiver')
                s=await read(client,mac)
                print(f'CoCoNac release={s.release} slot=app{s.slot} healthy={s.healthy}',flush=True)
                if s.release==release:
                    if previous is not None and previous==s.slot:
                        raise Refused('Slot did not change')
                    return release
                if release<s.release:
                    raise Refused('Downgrade refused')
                if s.phase==IDLE:
                    if previous is not None:
                        check_error(s)
                    previous=s.slot
                    await send(client,mac,package)
                else:
                    print('Board busy, waiting for next advertisement',flush=True)
        except Refused:
            raise
        except Exception as exc:
            print(f'BLE attempt {attempt+1}: {type(exc).__name__} {exc}',flush=True)
        await asyncio.sleep(6)
    raise ConnectionError('New version has not been confirmed')


def base_mac(address):
    # ESP.getEfuseMac() stores the first octet in the least significant byte.
    return bytes.fromhex(address.replace(':',''))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    src=parser.add_mutually_exclusive_group(required=True)
    src.add_argument('--file',type=Path)
    src.add_argument('--inbox',type=Path)
    parser.add_argument('--peripheral',required=True,help='Pinned CoreBluetooth peripheral UUID')
    parser.add_argument('--mac',required=True,help='Base MAC printed by this ESP32-S3')
    args=parser.parse_args()
    mac=base_mac(args.mac)
    if len(mac)!=6:
        raise ValueError('Bad MAC')
    if args.inbox:
        import fcntl
        lock=(args.inbox.parent/'.lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        candidates=[]
        for f in args.inbox.glob('*.ota.bin'):
            if f.is_symlink() or not f.is_file() or f.stat().st_size>SLOT+128:
                continue
            try:
                candidates.append((verify(f.read_bytes()),f))
            except Exception as e:
                print('Ignored invalid package',f.name,type(e).__name__,flush=True)
        if not candidates:
            return
        _,path=max(candidates)
    else:
        path=args.file
    package=path.read_bytes()
    result=asyncio.run(update(package,args.peripheral,mac))
    print(f'BLE VERIFIED {result}',flush=True)
    if args.inbox:
        archive=args.inbox.parent/'verified'
        archive.mkdir(mode=0o700,exist_ok=True)
        if path.exists() and path.read_bytes()==package:
            os.replace(path,archive/f'{result}-{path.name}')
        for version,f in candidates:
            if version<result and f.exists() and verify(f.read_bytes())==version:
                skipped=args.inbox.parent/'superseded'
                skipped.mkdir(mode=0o700,exist_ok=True)
                os.replace(f,skipped/f'{version}-{f.name}')


if __name__=='__main__':
    try:
        main()
    except (Refused,ConnectionError) as exc:
        raise SystemExit(str(exc))
