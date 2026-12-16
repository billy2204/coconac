"""Check the actual linked OTA app, including the manual recovery path."""
from pathlib import Path
import argparse
import hashlib


def check(image, batch=False):
    assert image[0] == 0xe9 and int.from_bytes(image[12:14], 'little') == 9
    assert hashlib.sha256(image[:-32]).digest() == image[-32:]
    # The previous release can also capture PCM. Reject it even if the
    # recording commands are present, as it still registers radio handlers.
    unwanted = (b'/monitor\0', b'CoCo-Mic-', b'coco-monitor\0', b'192.168.1.4\0',
                b'6e400001-b5a3-', b'PAIRSTAT\0', b'BRIDGE ')
    assert not any(marker in image for marker in unwanted), 'Network/model commands present'
    # BLE upload keeps Wi-Fi setup and the IP audio service out of the image.
    for marker in (b'acf01800-c074-4dcc-99f9-47ad98ad1852', b'BLE TX', b'RETRY', b'SAVED'):
        assert (marker in image) == batch, marker
    for required in (b'COCO-S3-OTA:', b'/update\0', b'COCOS3V1', b'MICSTAT ',
                     b'MIC READ %u', b'MIC REC', b'coco-i2s-rx'):
        assert required in image, required


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('--batch', action='store_true')
    args = parser.parse_args()
    check(args.app.read_bytes(), args.batch)
    print('PASS ESP32-S3 signed recovery and capture profile', 'batch' if args.batch else 'offline')
