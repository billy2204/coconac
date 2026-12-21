"""Publish a verified BLE package into the website's same-origin release directory."""
import hashlib
import json
from pathlib import Path
import re
import sys
from ble_update import verify

root = Path(__file__).resolve().parents[2]
directory = root / "web/public/firmware"
header = (root / "hardware/firmware/esp32s3_resume/ota_release.h").read_text()
version = re.search(r'#define COCO_VERSION "(\d+\.\d+\.\d+)"',header)[1]
release = int(re.search(r'#define COCO_RELEASE (\d+)',header)[1])
package = Path(sys.argv[1]).read_bytes()
if verify(package) != release or version.encode()+b'\x00' not in package[128:]:
    raise ValueError("Package and source version differ")
name = f"CoCoNac-{version}-{release}.ota.bin"
manifest = dict(schema=1,product="CoCoNac", hardware="ESP32-S3 N16R8",version=version,
                build=release, format="COCOS3V1", size=len(package),
                sha256=hashlib.sha256(package).hexdigest(), url="/firmware/"+name,
                releaseUrl=f"https://github.com/billy2204/coconac/releases/tag/v{version}-build.{release}",
                notes=sys.argv[2])
directory.mkdir(parents=True,exist_ok=True)
(directory/name).write_bytes(package)
(directory/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
