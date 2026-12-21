import asyncio
import struct
import subprocess
from types import SimpleNamespace
import pytest


def test_smp_codec(tmp_path):
    exe = tmp_path/'smp_test'
    subprocess.run(['clang++','-Wall','-Wextra','-std=c++17','-O2','-I',
                    'firmware/esp32s3_resume','tests/firmware/smp_test.cpp','-o',str(exe)],check=True)
    assert subprocess.check_output([exe],text=True).strip()=='PASS'


def test_raw_app_after_reconnect():
    cbor2=pytest.importorskip('cbor2')
    pytest.importorskip('bleak')
    from scripts import ble_bin
    app=bytes(range(256))*40
    auth=bytes(range(128))

    class Fake:
        services=SimpleNamespace(get_characteristic=lambda u:SimpleNamespace(max_write_without_response_size=182))
        buffered=bytearray()
        written=bytearray(app[:700])
        dropped=False

        async def start_notify(self,char,cb):
            assert char==ble_bin.SMP
            self.cb=cb

        async def write_gatt_char(self,char,part,response):
            assert not response and len(part)<=182
            self.buffered.extend(part)
            if len(self.buffered)<8:
                return
            op,flags,n,group,seq,cmd=struct.unpack_from('>BBHHBB',self.buffered)
            if len(self.buffered)<8+n:
                return
            assert (op,flags,group,cmd)==(2,0,1,1)
            req=cbor2.loads(self.buffered[8:])
            self.buffered.clear()
            if req['off']==0:
                assert req['auth']==auth and req['len']==len(app)
                assert req['data']==app[:len(req['data'])]
            elif not self.dropped:
                self.dropped=True
            else:
                assert req['off']==len(self.written)
                self.written.extend(req['data'])
            raw=cbor2.dumps(dict(rc=0,off=len(self.written)))
            reply=struct.pack('>BBHHBB',3,0,len(raw),1,seq,1)+raw
            self.cb(char,reply[:5])
            self.cb(char,reply[5:])

    device=Fake()
    asyncio.run(ble_bin.send(device,app,auth))
    assert device.dropped and device.written==app
