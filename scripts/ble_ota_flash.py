"""Flash firmware .bin to CoCoNac ESP32-S3 over BLE OTA using bleak."""

from __future__ import annotations

import argparse
import asyncio
import struct
import time
from pathlib import Path

from bleak import BleakClient, BleakScanner

COCO_SERVICE_UUID = "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
CHAR_OTA_CONTROL_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26ab"
CHAR_OTA_DATA_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26ac"


async def ble_ota_flash(bin_path: Path, name_prefix: str = "CoCo", chunk_size: int = 240) -> None:
    data = bin_path.read_bytes()
    total = len(data)
    print(f"[OTA] Firmware: {bin_path} ({total:,} bytes)")
    print(f"[OTA] Scanning BLE for '{name_prefix}*' or service {COCO_SERVICE_UUID}...")

    devices = await BleakScanner.discover(timeout=8.0, return_adv=True)
    target = None
    for dev, adv in devices.values():
        dname = (dev.name or adv.local_name or "").strip()
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        if COCO_SERVICE_UUID in uuids or dname.lower().startswith(name_prefix.lower()):
            target = dev
            print(f"[OTA] Found device: name={dname!r}, address={dev.address}, rssi={adv.rssi}")
            break

    if target is None:
        seen = [
            f"{(d.name or a.local_name or '?')} ({d.address})"
            for d, a in list(devices.values())[:15]
        ]
        raise RuntimeError(
            f"No CoCoNac BLE device found. Nearby BLE devices ({len(devices)}): {seen}"
        )

    async with BleakClient(target, timeout=15.0) as client:
        print(f"[OTA] Connected to {target.address} (MTU={getattr(client, 'mtu_size', '?')})")
        mtu = getattr(client, "mtu_size", 247) or 247
        eff_chunk = min(chunk_size, max(20, mtu - 3))
        print(f"[OTA] Effective chunk size: {eff_chunk} bytes")

        # 1. Start OTA: [0x01, uint32_le total_size]
        start_pkt = struct.pack("<BI", 0x01, total)
        await client.write_gatt_char(CHAR_OTA_CONTROL_UUID, start_pkt, response=True)
        print("[OTA] Sent START command. Streaming firmware...")

        t0 = time.perf_counter()
        last_print = -1
        for off in range(0, total, eff_chunk):
            chunk = data[off : off + eff_chunk]
            await client.write_gatt_char(CHAR_OTA_DATA_UUID, chunk, response=False)
            pct = int(((off + len(chunk)) * 100) / total)
            if pct >= last_print + 10 or off + len(chunk) >= total:
                elapsed = time.perf_counter() - t0
                kbps = (off + len(chunk)) / 1024.0 / max(elapsed, 0.001)
                print(f"[OTA] {pct:3d}% ({off + len(chunk):,}/{total:,} B) | {kbps:.1f} KB/s", flush=True)
                last_print = pct
            # Gentle pacing every 8 chunks so ESP32 Flash write doesn't drop BLE packets
            if ((off // eff_chunk) & 7) == 7:
                await asyncio.sleep(0.008)

        # 2. Finish OTA: [0x02]
        await asyncio.sleep(0.05)
        await client.write_gatt_char(CHAR_OTA_CONTROL_UUID, bytes([0x02]), response=True)
        elapsed = time.perf_counter() - t0
        print(f"[OTA] DONE! Sent END command in {elapsed:.1f}s. ESP32-S3 is rebooting into new firmware.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Flash CoCoNac ESP32-S3 via BLE OTA.")
    parser.add_argument(
        "--bin",
        type=str,
        default="firmware/esp32s3_coco/build/esp32s3_coco.ino.bin",
        help="Path to compiled .bin firmware.",
    )
    parser.add_argument("--name", type=str, default="CoCo", help="BLE device name prefix.")
    parser.add_argument("--chunk", type=int, default=240, help="Max BLE write chunk size.")
    args = parser.parse_args()
    asyncio.run(ble_ota_flash(Path(args.bin), name_prefix=args.name, chunk_size=args.chunk))


if __name__ == "__main__":
    main()
