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


async def ble_ota_flash(
    bin_path: Path,
    name_prefix: str = "CoCo",
    chunk_size: int = 512,
    window_chunks: int = 8,
) -> None:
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
        print(
            f"[OTA] Turbo Windowed Mode: chunk={eff_chunk} B, "
            f"ACK every {window_chunks} chunks ({eff_chunk * window_chunks:,} B)"
        )

        # 1. Start OTA: [0x01, uint32_le total_size]
        start_pkt = struct.pack("<BI", 0x01, total)
        await client.write_gatt_char(CHAR_OTA_CONTROL_UUID, start_pkt, response=True)
        print("[OTA] Sent START command. Streaming firmware...")

        t0 = time.perf_counter()
        last_print = -1
        pkt_idx = 0
        for off in range(0, total, eff_chunk):
            chunk = data[off : off + eff_chunk]
            is_last = (off + len(chunk)) >= total
            # Pipeline (window_chunks - 1) fast Write-Without-Response packets,
            # then synchronize with 1 Write-With-Response ACK barrier every ~4 KB Flash sector.
            need_ack = is_last or (window_chunks <= 1) or ((pkt_idx + 1) % window_chunks == 0)
            await client.write_gatt_char(CHAR_OTA_DATA_UUID, chunk, response=need_ack)
            pkt_idx += 1

            pct = int(((off + len(chunk)) * 100) / total)
            if pct >= last_print + 10 or is_last:
                elapsed = time.perf_counter() - t0
                kbps = (off + len(chunk)) / 1024.0 / max(elapsed, 0.001)
                print(f"[OTA] {pct:3d}% ({off + len(chunk):,}/{total:,} B) | {kbps:.1f} KB/s", flush=True)
                last_print = pct

        # 2. Finish OTA: [0x02]
        await client.write_gatt_char(CHAR_OTA_CONTROL_UUID, bytes([0x02]), response=True)
        elapsed = time.perf_counter() - t0
        avg_kbps = total / 1024.0 / max(elapsed, 0.001)

        # 3. Verify byte-for-byte status if firmware supports readable OTA_CONTROL
        try:
            st = await client.read_gatt_char(CHAR_OTA_CONTROL_UUID)
            if len(st) >= 5:
                code, written = struct.unpack("<BI", st[:5])
                if code == 0x02 and written == total:
                    print(
                        f"[OTA] VERIFIED 100% ({written:,}/{total:,} B) in {elapsed:.1f}s "
                        f"({avg_kbps:.1f} KB/s). ESP32-S3 is rebooting!"
                    )
                else:
                    raise RuntimeError(
                        f"OTA verification failed on ESP32: status=0x{code:02x}, written={written:,}/{total:,}"
                    )
            else:
                print(f"[OTA] DONE! Sent END in {elapsed:.1f}s ({avg_kbps:.1f} KB/s). Rebooting...")
        except Exception as exc:
            if "OTA verification failed" in str(exc):
                raise
            print(f"[OTA] DONE! Sent END in {elapsed:.1f}s ({avg_kbps:.1f} KB/s). Rebooting...")
        await asyncio.sleep(1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Flash CoCoNac ESP32-S3 via BLE OTA.")
    parser.add_argument(
        "--bin",
        type=str,
        default="firmware/esp32s3_coco/build/esp32s3_coco.ino.bin",
        help="Path to compiled .bin firmware.",
    )
    parser.add_argument("--name", type=str, default="CoCo", help="BLE device name prefix.")
    parser.add_argument("--chunk", type=int, default=512, help="Max BLE write chunk size.")
    parser.add_argument("--window", type=int, default=8, help="Chunks per ACK barrier (8 = ~4KB sector).")
    args = parser.parse_args()
    asyncio.run(
        ble_ota_flash(
            Path(args.bin),
            name_prefix=args.name,
            chunk_size=args.chunk,
            window_chunks=args.window,
        )
    )


if __name__ == "__main__":
    main()
