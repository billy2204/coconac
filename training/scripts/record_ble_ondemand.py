"""On-demand BLE collector for CoCoNac 2026122302+: sends 'G' to start recording, receives 10s clips, analyzes tap quality, and auto-retries until target taps are reached."""

import argparse
import asyncio
import json
import os
import struct
import time
import wave
from pathlib import Path

from bleak import BleakClient, BleakScanner
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import numpy as np
from scipy.signal import butter, sosfilt, sosfiltfilt, welch

HEADER = struct.Struct("<QIIIIQIII")
RATE = 16000
COUNT = 10 * RATE
RUNTIME = Path.home() / ".local/share/coco/monitor-20261216"

SERVICE = "acf01800-c074-4dcc-99f9-47ad98ad1852"
CONTROL = "acf01801-c074-4dcc-99f9-47ad98ad1852"
DATA = "acf01802-c074-4dcc-99f9-47ad98ad1852"

HP_SOS = butter(4, 80 / (RATE / 2), btype="highpass", output="sos").astype(np.float32)


async def control(board, aes, value, aad):
    iv = os.urandom(12)
    await board.write_gatt_char(CONTROL, iv + aes.encrypt(iv, value, aad), response=True)
    return iv


def write_wav(path, width, data):
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as f:
        f.setparams((1, width, RATE, 0, "NONE", "NONE"))
        f.writeframes(data)
    tmp.replace(path)


def detect_taps(xf):
    frame_len = 160
    n_frames = len(xf) // frame_len
    frames = xf[: n_frames * frame_len].reshape(n_frames, frame_len)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-18)
    noise_floor = float(np.percentile(rms, 30))
    peak_rms = float(np.max(rms))
    abs_thresh = max(0.008, noise_floor * 5.0, peak_rms * 0.25)

    onsets = []
    f_idx = 1
    max_f = (len(xf) - 3040) // frame_len
    while f_idx < max_f:
        if rms[f_idx] >= abs_thresh:
            start = f_idx * frame_len
            end = min(len(xf) - 3040, start + frame_len * 2)
            seg = np.abs(xf[start:end])
            local_peak = float(np.max(seg)) if len(seg) else 0.0
            if local_peak >= 0.02:
                cross = np.where(seg >= local_peak * 0.2)[0]
                onset = start + int(cross[0]) if len(cross) else start
                if 160 <= onset <= len(xf) - 3040:
                    w = xf[onset - 160 : onset + 3040]
                    pre_rms = float(np.sqrt(np.mean(w[:160] ** 2) + 1e-18))
                    post_rms = float(np.sqrt(np.mean(w[160:1120] ** 2) + 1e-18))
                    decay_rms = float(np.sqrt(np.mean(w[1600:] ** 2) + 1e-18))
                    snr_db = float(20 * np.log10((post_rms + 1e-12) / max(noise_floor, pre_rms, 1e-12)))
                    decay_db = float(20 * np.log10((post_rms + 1e-12) / (decay_rms + 1e-12)))
                    if snr_db >= 8.0 and decay_db >= 3.0:
                        onsets.append(
                            dict(
                                onset=int(onset),
                                snr_db=round(snr_db, 2),
                                decay_db=round(decay_db, 2),
                                peak=round(float(np.max(np.abs(w))), 4),
                            )
                        )
                        f_idx += 32
                        continue
        f_idx += 1
    return onsets, noise_floor


def analyze_clip(raw, min_taps=2):
    a = np.frombuffer(raw, "u1").reshape(-1, 3).astype(np.int32)
    v = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
    x = ((v ^ 0x800000) - 0x800000) / 8388608.0
    xf = sosfilt(HP_SOS, x).astype(np.float32)

    f, p = welch(x, RATE, nperseg=RATE)
    total = max(1e-24, float(p.sum()))
    y = sosfiltfilt(butter(4, [150, 3500], fs=RATE, btype="bandpass", output="sos"), x)

    def db(rms):
        return round(float(20 * np.log10(max(1e-12, rms))), 2)

    clips = int((np.abs(x) >= 8388592 / 8388608).sum())
    zeros = int((x == 0).sum())
    peak_dbfs = db(np.max(np.abs(x)))
    onsets, noise_floor = detect_taps(xf)

    issues = []
    if peak_dbfs < -48.0:
        issues.append("too_quiet")
    if clips >= 5:
        issues.append(f"clipping({clips})")
    if zeros >= 160:
        issues.append(f"dropout({zeros})")
    if len(onsets) < min_taps:
        issues.append(f"too_few_taps({len(onsets)}<{min_taps})")

    accepted = len(issues) == 0
    metrics = dict(
        accepted=accepted,
        issues=issues,
        tap_count=len(onsets),
        onsets=onsets,
        dc=round(float(x.mean()), 7),
        peak_dbfs=peak_dbfs,
        noise_floor_dbfs=db(noise_floor),
        clips=clips,
        zeros=zeros,
        below80_pct=round(100 * float(p[f < 80].sum()) / total, 4),
        peak_hz=int(f[np.argmax(p)]),
    )
    gain = min(10000, 0.8 / max(1e-9, np.max(np.abs(y))))
    return metrics, (y * gain * 32767).astype("<i2").tobytes()


async def send_trigger(aes, clip_seconds, timeout=30):
    dev = await BleakScanner.find_device_by_filter(
        lambda d, a: SERVICE in a.service_uuids, timeout=timeout, service_uuids=[SERVICE]
    )
    if dev is None:
        raise TimeoutError("Board not found for 'G' trigger")
    async with BleakClient(dev, timeout=20) as board:
        hello = bytes(await board.read_gatt_char(CONTROL))
        if len(hello) != 20 or hello[:4] != b"CC10":
            raise ValueError("unexpected BLE challenge")
        await control(board, aes, b"G", hello)
        print(f"[TRIGGER] Sent 'G' -> recording {clip_seconds}s now! Start tapping!", flush=True)


async def receive_one(board, aes, folder, fruit_id, label, expected_device, min_taps, should_finish, clip_seconds):
    clip_count = clip_seconds * RATE
    hello = bytes(await board.read_gatt_char(CONTROL))
    if len(hello) != 20 or hello[:4] != b"CC10":
        raise ValueError("unexpected BLE challenge")
    chunks = asyncio.Queue(maxsize=2048)

    def on_data(_, data):
        if not chunks.full():
            chunks.put_nowait(bytes(data))

    await board.start_notify(DATA, on_data)
    start = time.monotonic()
    aad = hello + await control(board, aes, b"R", hello)
    wire = bytearray()
    limit = HEADER.size + 3 * clip_count + 28
    retries = 0
    replay_until = 0.0
    while len(wire) < limit:
        try:
            chunk = await asyncio.wait_for(chunks.get(), 2.0)
        except asyncio.TimeoutError:
            chunk = None
        if chunk is not None:
            if not 4 < len(chunk) <= 512:
                raise ValueError("invalid BLE packet size")
            (at,) = struct.unpack_from("<I", chunk)
            if at < len(wire):
                continue
            if at == len(wire):
                if at + len(chunk) - 4 > limit:
                    raise ValueError("too much audio")
                wire.extend(chunk[4:])
                replay_until = 0.0
                continue
            if time.monotonic() < replay_until:
                continue
        if retries >= 10:
            raise TimeoutError("missing BLE data")
        while not chunks.empty():
            chunks.get_nowait()
        await board.write_gatt_char(CONTROL, struct.pack("<I", len(wire)), response=True)
        retries += 1
        replay_until = time.monotonic() + 0.75

    iv = bytes(wire[:12])
    packet = aes.decrypt(iv, bytes(wire[12:]), aad)
    elapsed = time.monotonic() - start
    device, release, seq, rate, frames, first, errors, overflow, connect = HEADER.unpack_from(packet)
    if (expected_device and device != expected_device) or rate != RATE or frames != clip_count or errors or overflow:
        raise ValueError("wrong identity, format or DMA failure")

    raw = packet[HEADER.size :]
    metrics, listen = analyze_clip(raw, min_taps=min_taps)
    cmd = should_finish(metrics)
    await control(board, aes, cmd, aad + iv)

    stem = folder / (time.strftime("%Y%m%d-%H%M%S") + f"-{seq:04d}")
    write_wav(Path(str(stem) + "-raw.wav"), 3, raw)
    write_wav(Path(str(stem) + "-listen.wav"), 2, listen)
    metrics.update(
        fruit_id=fruit_id,
        label=label,
        file=stem.name,
        device=f"{device:012x}",
        release=release,
        sequence=seq,
        first_sample=first,
        frames=frames,
        errors=errors,
        overflows=overflow,
        connect_ms=connect,
        transfer_ms=round(elapsed * 1000),
        retransmits=retries,
        next_cmd=cmd.decode(),
    )
    stem.with_suffix(".json").write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fruit", required=True)
    p.add_argument("--label", choices=["premature", "mature", "overmature"], required=True)
    p.add_argument("--target-taps", type=int, default=50)
    p.add_argument("--seconds", type=int, default=28, help="Clip duration matching firmware count")
    p.add_argument("--min-taps", type=int, default=2)
    p.add_argument("--max-clips", type=int, default=20)
    p.add_argument("--timeout", type=int, default=90)
    p.add_argument("--ota-on-finish", action="store_true")
    p.add_argument("--rollback-on-finish", action="store_true")
    p.add_argument("--single", action="store_true", help="Record/receive 1 clip, send 'S' to park in IDLE, and wait for user")
    p.add_argument("--pull-only", action="store_true", help="Do not send 'G'; pull pending clip and send 'S'")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()

    os.umask(0o077)
    aes = AESGCM(bytes.fromhex(json.loads((RUNTIME / "monitor.json").read_text())["key"]))
    addr_file = RUNTIME / "monitor-address.json"
    expected_device = int(json.loads(addr_file.read_text())["device"], 16) if addr_file.exists() else 0
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)

    # Count previously accepted taps in this fruit folder.
    existing_taps = 0
    for jf in sorted(args.out.glob("202*.json")):
        try:
            d = json.loads(jf.read_text())
            if d.get("accepted"):
                existing_taps += int(d.get("tap_count", 0))
        except Exception:
            pass

    collected_taps = existing_taps
    accepted_clips = 0
    attempt = 0

    def decide_cmd(metrics):
        if args.single or args.pull_only:
            return b"X" if args.rollback_on_finish else (b"O" if args.ota_on_finish else b"S")
        next_taps = collected_taps + (metrics["tap_count"] if metrics["accepted"] else 0)
        done = next_taps >= args.target_taps or attempt >= args.max_clips
        if done:
            return b"X" if args.rollback_on_finish else (b"O" if args.ota_on_finish else b"S")
        return b"N"

    print(
        f"[ONDEMAND] Fruit={args.fruit} ({args.label}) existing={existing_taps}/{args.target_taps} taps | clip={args.seconds}s | out={args.out}",
        flush=True,
    )
    if not args.pull_only:
        await send_trigger(aes, args.seconds, timeout=args.timeout)
        await asyncio.sleep(args.seconds + 1.0)

    while collected_taps < args.target_taps and attempt < args.max_clips:
        attempt += 1
        print(f"[{attempt}/{args.max_clips}] Waiting for CoCoNac BLE clip...", flush=True)
        dev = await BleakScanner.find_device_by_filter(
            lambda d, a: SERVICE in a.service_uuids, timeout=args.timeout, service_uuids=[SERVICE]
        )
        if dev is None:
            print("[TIMEOUT] No BLE clip received.", flush=True)
            break
        try:
            async with BleakClient(dev, timeout=20) as board:
                m = await asyncio.wait_for(
                    receive_one(
                        board,
                        aes,
                        args.out,
                        args.fruit,
                        args.label,
                        expected_device,
                        args.min_taps,
                        decide_cmd,
                        args.seconds,
                    ),
                    180,
                )
        except Exception as exc:
            print(f"[ERROR] {type(exc).__name__}: {exc} -> retry scan", flush=True)
            await asyncio.sleep(2)
            continue

        if m["accepted"]:
            collected_taps += m["tap_count"]
            accepted_clips += 1
            status = "ACCEPT"
        else:
            status = f"RETRY ({', '.join(m['issues'])})"
        print(
            f"[{status}] {m['file']} | taps={m['tap_count']} | total={collected_taps}/{args.target_taps} "
            f"| peak={m['peak_dbfs']}dBFS noise={m['noise_floor_dbfs']}dBFS hz={m['peak_hz']} "
            f"| tx={m['transfer_ms']}ms next={m['next_cmd']}",
            flush=True,
        )
        if m["next_cmd"] != "N":
            break
        await asyncio.sleep(args.seconds + 1.0)

    summary = dict(
        fruit_id=args.fruit,
        label=args.label,
        target_taps=args.target_taps,
        collected_taps=collected_taps,
        accepted_clips=accepted_clips,
        total_attempts=attempt,
    )
    (args.out / "session_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"[DONE] {json.dumps(summary)}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
