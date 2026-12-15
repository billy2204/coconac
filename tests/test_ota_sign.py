import hashlib
import struct
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.exceptions import InvalidSignature

from scripts import ota_sign

RELEASE = 2026121502


def fixture(chip=9, size=65536):
    image = bytearray(size - 32)
    image[0], image[12], image[23] = 0xE9, chip, 1
    tag = f"COCO-S3-OTA:{RELEASE}".encode()
    image[64:64 + len(tag)] = tag
    return bytes(image) + hashlib.sha256(image).digest()


def test_package():
    key = ec.generate_private_key(ec.SECP256R1())
    image = fixture()
    blob = ota_sign.sign(key, image, RELEASE)
    assert blob[128:] == image
    assert struct.unpack('<8sII32s', blob[:48]) == (
        b'COCOS3V1', RELEASE, len(image), hashlib.sha256(image).digest())
    signature = blob[49:49 + blob[48]]
    assert 8 <= len(signature) <= 72 and not any(blob[49 + blob[48]:128])
    key.public_key().verify(signature, blob[:48], ec.ECDSA(hashes.SHA256()))
    modified = bytearray(blob[:48])
    modified[8] ^= 1
    with pytest.raises(InvalidSignature):
        key.public_key().verify(signature, bytes(modified), ec.ECDSA(hashes.SHA256()))


@pytest.mark.parametrize('image,release', [
    (fixture(chip=0), RELEASE), (fixture(size=65535), RELEASE),
    (fixture(), RELEASE + 1), (fixture()[:-1] + b'X', RELEASE),
], ids=['chip', 'size', 'version', 'integrity'])
def test_reject(image, release):
    with pytest.raises(ValueError):
        ota_sign.sign(ec.generate_private_key(ec.SECP256R1()), image, release)


@pytest.mark.parametrize('release', [2026121502, 2026121503, 2026121505, 2026121506, 2026121507])
def test_installed_release(release):
    root = Path(__file__).resolve().parents[1]
    blob = (root / f'artifacts/ota/CoCo-S3-{release}.ota.bin').read_bytes()
    header = (root / 'firmware/esp32s3_resume/ota_public.h').read_text()
    der = bytes(map(int, header.split('{')[1].split('}')[0].split(',')))
    pub = ota_sign.ser.load_der_public_key(der)
    pub.verify(blob[49:49+blob[48]], blob[:48], ec.ECDSA(hashes.SHA256()))
    assert struct.unpack('<8sII32s', blob[:48]) == (
        b'COCOS3V1', release, len(blob)-128, hashlib.sha256(blob[128:]).digest())
    assert b'BRIDGE ' not in blob[128:]
    assert f'COCO-S3-OTA:{release}\0'.encode() in blob[128:]
