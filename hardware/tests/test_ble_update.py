import subprocess


def test_ble_ota_buffer(tmp_path):
    exe = tmp_path / 'buffer'
    subprocess.run(['g++', '-std=c++17', '-O2', '-I', 'firmware/esp32s3_resume',
                    'tests/firmware/ble_ota_test.cpp', '-o', str(exe)], check=True)
    assert subprocess.check_output([str(exe)], text=True).strip() == 'PASS'


def test_signed_ble_profile(tmp_path):
    import hashlib
    import pytest
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.exceptions import InvalidSignature
    from scripts import ble_update as ble, ota_sign

    key=ec.generate_private_key(ec.SECP256R1())
    header=tmp_path/'ota_public.h'
    header.write_text(ota_sign.public_header(key))
    def fixture(extra=b''):
        image=bytearray(65536-32)
        image[0],image[12],image[23]=0xe9,9,1
        tags='\0'.join(['COCO-S3-OTA:123',ble.SERVICE,ble.STATUS,ble.UPLOAD,ble.PRODUCT,'']).encode()+extra
        image[64:64+len(tags)]=tags
        return ota_sign.sign(key,bytes(image)+hashlib.sha256(image).digest(),123)
    pkg=fixture()
    assert ble.verify(pkg,header)==123
    with pytest.raises(ble.Refused):
        ble.verify(fixture(b'/update\0'),header)
    with pytest.raises(ble.Refused):
        ble.verify(pkg[:-1]+bytes([pkg[-1]^1]),header)
    with pytest.raises(InvalidSignature):
        ble.verify(pkg[:50]+bytes([pkg[50]^1])+pkg[51:],header)


def test_sender_retries_gap_and_checks_identity():
    import asyncio
    import struct
    from types import SimpleNamespace
    import pytest
    from scripts import ble_update as ble
    class Client:
        services=SimpleNamespace(get_characteristic=lambda uuid:SimpleNamespace(max_write_without_response_size=20))
        is_connected=True
        buf=bytearray()
        dropped=False
        async def write_gatt_char(self,char,packet,response):
            offset,=struct.unpack_from('<I',packet)
            assert len(packet)<=20
            if offset==176 and not self.dropped:
                self.dropped=True
                return
            if len(self.buf)==offset:
                self.buf.extend(packet[4:])
        async def read_gatt_char(self,uuid):
            phase=ble.REBOOT if len(self.buf)==len(pkg) else ble.RECEIVE
            return struct.pack('<BBBBIII6sBB',1,phase,0,1,123,len(self.buf),len(pkg),b'ABCDEF',0,0)
    client=Client()
    pkg=bytes(range(256))*6
    with pytest.raises(ble.Refused):
        asyncio.run(ble.read(client,b'FEDCBA'))
    asyncio.run(ble.send(client,b'ABCDEF',pkg))
    assert client.dropped and client.buf==pkg


def test_status_byte_order():
    from scripts.ble_update import base_mac
    assert base_mac('01:23:45:67:89:ab') == (0xab8967452301).to_bytes(8, 'little')[:6]


def test_mac_fallback_when_advertisement_is_missing(monkeypatch):
    import asyncio
    import sys
    from types import SimpleNamespace
    from scripts import ble_update as ble

    async def scan(*args, **kwargs):
        return None

    monkeypatch.setattr(ble, "connected_mac_device", scan)

    monkeypatch.setitem(sys.modules, 'bleak', SimpleNamespace(
        BleakScanner=SimpleNamespace(find_device_by_filter=scan)))
    monkeypatch.setattr(sys, 'platform', 'darwin')
    pinned = '11111111-2222-3333-4444-555555555555'
    assert asyncio.run(ble.find(pinned)) == pinned


def test_no_ota_writes_to_legacy_control(monkeypatch):
    import asyncio
    import sys
    from types import SimpleNamespace
    import pytest
    from scripts import ble_update as ble

    class LegacyBoard:
        services = SimpleNamespace(get_service=lambda uuid: None)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def write_gatt_char(self, *args, **kwargs):
            pytest.fail('Old BLE service only accepts language selection')

    async def find(peripheral):
        return peripheral

    monkeypatch.setitem(sys.modules, 'bleak', SimpleNamespace(
        BleakClient=lambda *args, **kwargs: LegacyBoard()))
    monkeypatch.setattr(ble, 'find', find)
    monkeypatch.setattr(ble, 'verify', lambda package: 2026121805)
    with pytest.raises(ble.Refused, match='no BLE OTA receiver'):
        asyncio.run(ble.update(b'fixture', 'pinned', b'ABCDEF'))


def test_ble_display(tmp_path):
    exe = tmp_path / 'display'
    subprocess.run(['g++', '-std=c++17', '-O2', '-I', 'firmware/esp32s3_resume',
                    'tests/firmware/ble_display_test.cpp', '-o', str(exe)], check=True)
    assert subprocess.check_output([str(exe)], text=True).strip() == 'PASS'


def test_mac_reuses_connection_before_scan(monkeypatch):
    import asyncio
    import sys
    from types import SimpleNamespace
    from scripts import ble_update as ble

    target = object()

    async def cached(uid):
        assert uid == "pinned"
        return target

    monkeypatch.setitem(sys.modules, "bleak", SimpleNamespace(BleakScanner=None))
    monkeypatch.setattr(ble, "connected_mac_device", cached)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert asyncio.run(ble.find("pinned")) is target


def test_recovery_policy(tmp_path):
    exe=tmp_path/'recovery'
    subprocess.run(['g++','-std=c++17','-O2','-I','firmware/esp32s3_resume',
                    'tests/firmware/recovery_test.cpp','-o',str(exe)],check=True)
    assert subprocess.check_output([str(exe)],text=True).strip()=='PASS'
