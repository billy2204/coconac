"""Receive authenticated 10-second BLE clips from CoCoNac and measure unfiltered PCM."""
import argparse
import json
import os
from pathlib import Path
import asyncio
from bleak import BleakClient, BleakScanner
import struct
import time
import wave

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import numpy as np
from scipy.signal import butter, sosfiltfilt, welch

HEADER = struct.Struct('<QIIIIQIII')
DEVICE = 0xc878e48fcba4
RATE = 16000
COUNT = 10*RATE
RUNTIME = Path.home()/'.local/share/coco/monitor-20261216'


SERVICE = 'acf01800-c074-4dcc-99f9-47ad98ad1852'
CONTROL = 'acf01801-c074-4dcc-99f9-47ad98ad1852'
DATA = 'acf01802-c074-4dcc-99f9-47ad98ad1852'


async def control(board, aes, value, aad):
    iv = os.urandom(12)
    await board.write_gatt_char(CONTROL,iv+aes.encrypt(iv,value,aad),response=True)
    return iv


def wav(path, width, data):
    tmp = path.with_suffix('.tmp')
    with wave.open(str(tmp), 'wb') as f:
        f.setparams((1,width,RATE,0,'NONE','NONE'))
        f.writeframes(data)
    tmp.replace(path)


def analyze(raw):
    a = np.frombuffer(raw, 'u1').reshape(-1,3).astype(np.int32)
    v = a[:,0] | (a[:,1]<<8) | (a[:,2]<<16)
    x = ((v ^ 0x800000)-0x800000)/8388608.
    f, p = welch(x,RATE,nperseg=RATE)
    total = max(1e-24,float(p.sum()))
    y = sosfiltfilt(butter(4,[150,3500],fs=RATE,btype='bandpass',output='sos'),x)
    # Compare the same lag and start trim as the earlier LAN test.
    z = y[8000:]
    left, right = z[:-1639],z[1639:]
    corr = np.mean(left*right)/max(1e-24,np.sqrt(np.mean(left**2)*np.mean(right**2)))
    def db(rms):
        return round(float(20*np.log10(max(1e-12,rms))),2)
    levels = np.sqrt(np.mean(y.reshape(-1,1600)**2,axis=1))
    metrics = dict(dc=round(float(x.mean()),7), peak_dbfs=db(np.max(abs(x))),
                   clips=int((np.abs(x)>=8388592/8388608).sum()),
                   zeros=int((x==0).sum()), below80_pct=round(100*float(p[f<80].sum())/total,4),
                   peak_hz=int(f[np.argmax(p)]), voice_band_dbfs=db(np.sqrt(np.mean(y*y))),
                   voice_p10_dbfs=db(np.percentile(levels,10)),voice_p90_dbfs=db(np.percentile(levels,90)),
                   repeat_102ms=round(float(corr),4))
    gain = min(10000,0.8/max(1e-9,np.max(abs(y))))
    metrics['listen_gain_db'] = db(gain)
    return metrics, (y*gain*32767).astype('<i2').tobytes()


async def receive(board, aes, folder, remaining):
    hello = bytes(await board.read_gatt_char(CONTROL))
    if len(hello)!=20 or hello[:4]!=b'CC10':
        raise ValueError('unexpected BLE challenge')
    chunks = asyncio.Queue(maxsize=2048)

    def on_data(_, data):
        if not chunks.full():
            chunks.put_nowait(bytes(data))

    await board.start_notify(DATA,on_data)
    start = time.monotonic()
    aad = hello+await control(board,aes,b'R',hello)
    wire = bytearray()
    limit = HEADER.size+3*COUNT+28
    retries = 0
    replay_until = 0
    while len(wire)<limit:
        try:
            chunk = await asyncio.wait_for(chunks.get(),2.0)
        except asyncio.TimeoutError:
            chunk = None
        if chunk is not None:
            if not 4<len(chunk)<=512:
                raise ValueError('invalid BLE packet size')
            at, = struct.unpack_from('<I',chunk)
            if at<len(wire):
                continue
            if at==len(wire):
                if at+len(chunk)-4>limit:
                    raise ValueError('too much audio')
                wire.extend(chunk[4:])
                replay_until = 0
                continue
            if time.monotonic()<replay_until:
                continue
        if retries>=10:
            raise TimeoutError('missing BLE data')
        # The board retains the same encrypted clip until an authenticated ACK.
        # Drop queued packets beyond the first missing offset before replay.
        while not chunks.empty():
            chunks.get_nowait()
        await board.write_gatt_char(CONTROL,struct.pack('<I',len(wire)),response=True)
        retries += 1
        # Notifications sent before the write response may still be in flight.
        replay_until = time.monotonic()+0.75
    iv = bytes(wire[:12])
    packet = aes.decrypt(iv,bytes(wire[12:]),aad)
    elapsed = time.monotonic()-start
    device, release, seq, rate, frames, first, errors, overflow, connect = HEADER.unpack_from(packet)
    if device != DEVICE or rate != RATE or frames != COUNT or errors or overflow:
        raise ValueError('wrong identity, format or DMA failure')
    raw = packet[HEADER.size:]
    stem = folder/(time.strftime('%Y%m%d-%H%M%S')+'-%04d'%seq)
    wav(Path(str(stem)+'-raw.wav'),3,raw)
    await control(board,aes,b'S' if remaining == 1 else b'N',aad+iv)
    result, listen = analyze(raw)
    result.update(file=stem.name, release=release, sequence=seq, first_sample=first,
                  frames=frames, errors=errors, overflows=overflow, connect_ms=connect,
                  transfer_ms=round(elapsed*1000), retransmits=retries)
    wav(Path(str(stem)+'-listen.wav'),2,listen)
    stem.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count',type=int,default=3)
    p.add_argument('--timeout',type=int,default=120)
    p.add_argument('--out',type=Path,default=Path.home()/'Documents/CoCo-mic-recordings'/time.strftime('%Y%m%d-%H%M%S-BLE'))
    args = p.parse_args()
    if args.count<1 or args.timeout<1:
        p.error('count and timeout must be positive')
    os.umask(0o077)
    aes = AESGCM(bytes.fromhex(json.loads((RUNTIME/'monitor.json').read_text())['key']))
    print('Waiting for',args.count,'BLE clips in',args.out,flush=True)
    for remaining in range(args.count,0,-1):
        dev = await BleakScanner.find_device_by_filter(
            lambda d,a: SERVICE in a.service_uuids,timeout=args.timeout,service_uuids=[SERVICE])
        if dev is None:
            raise SystemExit('Timed out waiting for CoCoNac BLE')
        async with BleakClient(dev,timeout=20) as board:
            args.out.mkdir(mode=0o700,parents=True,exist_ok=True)
            result = await asyncio.wait_for(receive(board,aes,args.out,remaining),115)
            print(json.dumps(result),flush=True)
        if remaining>1:
            await asyncio.sleep(3)

if __name__ == '__main__':
    asyncio.run(main())
