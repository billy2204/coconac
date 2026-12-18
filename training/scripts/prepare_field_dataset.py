"""Create a local, session-aware data bundle from paired 16 kHz CoCoNac recordings."""

import argparse
import csv
import hashlib
import json
import os
import re
import zlib
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import sosfilt

from scripts.analyze_field_taps import alignment, audio
from scripts.features import SOS, logmel

# Operator confirmed both IDs refer to one physical coconut.
ALIASES = {"VN-20261218-01": "VN-20261218-03"}


def identity(fruit_id):
    return ALIASES.get(fruit_id, fruit_id)


def cut(samples, onset):
    if 160 <= onset <= len(samples) - 3040:
        return samples[onset - 160 : onset + 3040]


def read_sessions(log, first):
    rows, current = [], []
    for line in log.splitlines():
        fields = dict(re.findall(r"(\w+)=([^\s]+)", line))
        if "AUTOGATE " in line:
            kind = "incomplete" if fields["accepted"] == "1" else "rejected"
            rows.append(
                dict(
                    onset=int(fields["onset"]) - first,
                    kind=kind,
                    gate=float(fields["score"]),
                    session_id=None,
                    tap=None,
                )
            )
        elif "AUTOTAP " in line:
            if not rows or rows[-1]["kind"] != "incomplete" or rows[-1]["tap"] is not None:
                raise ValueError("Unmatched firmware tap")
            number = int(fields["tap"].split("/")[0])
            if number == 1:
                current = []
            rows[-1].update(
                session_id=int(fields["id"]),
                tap=number,
                board_scores=list(map(float, fields["p"].split(","))),
            )
            current.append(rows[-1])
        elif "AUTOTIMEOUT " in line:
            current = []
        elif "AUTOFRUIT " in line and fields["state"] != "more":
            if len(current) != int(fields["taps"]) or any(
                r["session_id"] != int(fields["id"]) or r["tap"] != n
                for n, r in enumerate(current, 1)
            ):
                raise ValueError("Missing, reordered or mixed tap IDs")
            if fields["state"] == "accepted":
                for r in current:
                    r["kind"] = "accepted"
            current = []
    return rows


def quality(raw, filtered):
    issues = []
    if not np.isfinite(filtered).all() or np.max(abs(filtered)) < 1e-8:
        issues.append("silence")
    if np.max(abs(raw)) >= 0.999969:
        issues.append("clip")
    if np.any(np.convolve((raw == 0).astype(int), np.ones(32, dtype=int), "valid") >= 32):
        issues.append("dropout")
    return issues


def metrics(wave):
    power = abs(np.fft.rfft(wave)) ** 2
    freq = np.fft.rfftfreq(3200, 1 / 16000)

    def db_ratio(a, b):
        return float(10 * np.log10((a + 1e-20) / (b + 1e-20)))

    return dict(
        peak_hz=int(freq[16 + power[16:].argmax()]),
        high_fraction=float(power[200:].sum() / (power.sum() + 1e-20)),
        decay_db=db_ratio(np.mean(wave[160:960] ** 2), np.mean(wave[1600:] ** 2)),
        peak_ms=float(np.argmax(abs(wave)) / 16 - 10),
    )


def write_features(dest, rows, waves, features):
    np.savez_compressed(
        dest,
        key=np.asarray([r["key"] for r in rows], str),
        group=np.asarray([r["fruit_id"] or "" for r in rows], str),
        reported=np.asarray([r["reported"] or "" for r in rows], str),
        confirmed=np.asarray([r["confirmed"] for r in rows], bool),
        use=np.asarray([r["use"] for r in rows], str),
        wave=np.asarray(waves, "<f4").reshape(-1, 3200),
        logmel=np.asarray(features, "<f4").reshape(-1, 40, 20),
    )


def verified(folder, meta):
    for name in ["mac.wav", "esp-raw.wav", "uart.log"]:
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != meta["sha256"][name]:
            raise ValueError(f"{folder}/{name}: checksum mismatch")
    log = (folder / "uart.log").read_text()
    crc = re.search(r"AUDIO format=.*?first=(\d+).*?crc=([0-9a-fA-F]+)", log)
    if crc and int(crc[1]) != meta["esp_first_sample"]:
        raise ValueError(f"{folder}: wrong audio position")
    expected = crc[2] if crc else meta.get("crc32")
    if expected:
        rate, pcm = wavfile.read(folder / "esp-raw.wav")
        if rate != 16000 or pcm.dtype != np.int32 or zlib.crc32(pcm.tobytes()) != int(expected, 16):
            raise ValueError(f"{folder}: raw I2S CRC mismatch")
    return log


def load_rows(folder, meta, log, early):
    if "esp_first_sample" in meta:
        rows = read_sessions(log, meta["esp_first_sample"])
        if [(r["onset"], r["session_id"]) for r in rows if r["tap"]] != [
            (t["onset"], t["session_id"]) for t in meta["taps"]
        ]:
            raise ValueError(f"{folder}: tap annotations disagree with UART")
        return rows
    if early and meta["session"] == "20261218-200711-taps":
        # Earlier recorder lacked absolute tap locations. Use its archived paired
        # peak matches as review candidates only, with no inferred class labels.
        return [
            dict(
                onset=round(t * 16000),
                kind="candidate",
                gate=float(score),
                session_id=None,
                tap=None,
            )
            for t, score, *_ in json.loads(early.read_text())
        ]
    return []


def prepare(root, out, early=None):
    rows, sources, groups = [], [], {}
    signals = {"esp": [], "mac": []}
    seen = set()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for meta_path in sorted(root.rglob("fruit.json")):
        folder = meta_path.parent
        meta = json.loads(meta_path.read_text())
        log = verified(folder, meta)
        src = folder.relative_to(root).as_posix()
        group = identity(meta["fruit_id"])
        if group and groups.setdefault(group, meta["label"]) != meta["label"]:
            raise ValueError(f"Conflicting annotations for {group}")
        events = load_rows(folder, meta, log, early) if group else []
        info = dict(
            source=src,
            source_id=meta["fruit_id"],
            fruit_id=group,
            reported=meta["label"],
            verification=meta["verification"],
            sha256=meta["sha256"],
            events=len(events),
            source_use=meta["split"],
        )
        sources.append(info)
        if not events:
            continue
        x = audio(folder / "esp-raw.wav")
        y = audio(folder / "mac.wav")
        lag, corr = alignment(x, y)
        info.update(lag_ms=lag / 16, correlation=corr)
        xf, yf = [sosfilt(SOS, sig.astype("f4")) for sig in [x, y]]
        for e in events:
            i = e["onset"]
            key = f"{src.replace('/', '_')}_{i}"
            row = dict(
                key=key,
                source=src,
                fruit_id=group,
                reported=meta["label"],
                confirmed=bool(meta.get("confirmed", False)),
                **e,
            )
            row["use"] = "review"
            row["mac_ok"] = False
            row["issues"] = ""
            rows.append(row)
            raw, esp = cut(x, i), cut(xf, i)
            if esp is None:
                row["issues"] = "esp_bounds"
                continue
            flags = quality(raw, esp)
            digest = hashlib.sha256(raw.tobytes()).hexdigest()
            if digest in seen:
                flags.append("duplicate")
            seen.add(digest)
            if meta.get("audio_errors"):
                flags.append("recorder")
            if e["kind"] == "accepted" and not flags:
                row["use"] = "excluded_session" if meta["split"] == "exclude" else "development"
            row["issues"] = ",".join(flags)
            if flags:
                continue
            row.update(metrics(esp))
            mac = cut(yf, i - lag)
            if mac is None:
                row["mac_issue"] = "bounds"
            elif corr < 0.5 or quality(cut(y, i - lag), mac):
                row["mac_issue"] = "check_signal"
            else:
                # Compare local energy peaks as well as the recording-wide lag.
                def attack(w):
                    return int(np.argmax(np.convolve(w[:1120] ** 2, np.ones(80), "valid")))

                row["peak_delta_ms"] = (attack(mac) - attack(esp)) / 16
                row["mac_ok"] = abs(row["peak_delta_ms"]) <= 18
                if not row["mac_ok"]:
                    row["mac_issue"] = "peak_mismatch"
            for mic, w in [("esp", esp), ("mac", mac)]:
                if mic == "mac" and not row["mac_ok"]:
                    continue
                norm = (w / np.max(abs(w))).astype("f4")
                feature = logmel(norm)
                if not np.isfinite(feature).all():
                    raise ValueError(f"Invalid feature {key}")
                signals[mic].append((row, norm, feature))
                target = out / "clips" / row["use"] / mic
                target.mkdir(exist_ok=True, parents=True)
                wavfile.write(target / (key + ".wav"), 16000, np.rint(norm * 32767).astype("<i2"))
    if not rows:
        raise ValueError("No sessions found")
    for mic, records in signals.items():
        for subset in ("development", "review"):
            selected = [
                r for r in records if (r[0]["use"] == "development") == (subset == "development")
            ]
            write_features(
                out / f"{mic}_{subset}.npz", *(zip(*selected) if selected else ([], [], []))
            )
    with (out / "events.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    manifest = dict(
        sample_rate=16000,
        pre_samples=160,
        post_samples=3040,
        fruit_aliases=ALIASES,
        groups=groups,
        sources=sources,
        events=Counter(r["kind"] for r in rows),
        use=Counter(r["use"] for r in rows),
        paired=sum(r["mac_ok"] for r in rows),
        annotated_candidates_sha256=hashlib.sha256(early.read_bytes()).hexdigest()
        if early
        else None,
    )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    print(manifest["events"], manifest["use"], manifest["paired"], groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--early-candidates", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    prepare(args.root, args.out, args.early_candidates)
