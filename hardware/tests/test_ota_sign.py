import hashlib
import struct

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
