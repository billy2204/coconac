#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
out="$1"
python="${PYTHON:-python3}"
sketch=firmware/esp32s3_resume
release="$(awk '$2=="COCO_RELEASE"{print $3}' "$sketch/ota_release.h")"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
image="$out/build/esp32s3_resume.ino.bin"
package="$out/CoCoNac-$release.ota.bin"
fqbn='esp32:esp32:esp32s3:CPUFreq=240,USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=custom'
arduino-cli compile -j 6 --fqbn "$fqbn" --build-property 'compiler.cpp.extra_flags=-ffp-contract=off' \
  --build-path "$out/build" "$sketch"
"$python" scripts/ota_sign.py --release "$release" --app "$image" --out "$package"
"$python" - "$package" <<'PY'
from pathlib import Path
from scripts.ble_update import verify
import sys
print("Verified BLE package",verify(Path(sys.argv[1]).read_bytes()))
PY
