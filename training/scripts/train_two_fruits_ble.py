"""Select Top 100 best taps per fruit (NEW-NON-01 & NEW-GIA-01), fine-tune both FP32 models, verify CV & lossless export, and update firmware weights."""

import argparse
import hashlib
import json
import re
import sys
import wave
import zlib
from pathlib import Path

import numpy as np
from scipy.signal import sosfilt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.features import SOS, logmel
from scripts.retrain_field import digest, features, fit, patch, predict

RATE = 16000


def load_and_rank_fruit(folder: Path, class_id: int, top_k: int = 100):
    candidates = []
    seen_sha = set()
    for jf in sorted(folder.glob("202*.json")):
        m = json.loads(jf.read_text())
        if not m.get("accepted"):
            continue
        wav_path = jf.with_name(jf.stem + "-raw.wav")
        with wave.open(str(wav_path), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
        a = np.frombuffer(raw, "u1").reshape(-1, 3).astype(np.int32)
        v = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
        x = ((v ^ 0x800000) - 0x800000) / 8388608.0
        xf = sosfilt(SOS, x).astype(np.float32)

        for idx, ev in enumerate(m["onsets"]):
            o = int(ev["onset"])
            if o < 160 or o > len(xf) - 3040:
                continue
            w = xf[o - 160 : o + 3040].copy()
            raw_peak = float(np.max(np.abs(x[o - 160 : o + 3040])))
            hp_peak = float(np.max(np.abs(w)))
            if hp_peak < 1e-6:
                continue
            w_norm = (w / hp_peak).astype(np.float32)
            sha = hashlib.sha256(w_norm.tobytes()).hexdigest()
            if sha in seen_sha:
                continue
            seen_sha.add(sha)

            # Quality score: prefer high SNR, strong decay, and clean dynamic range (no near-clip).
            clip_penalty = 50.0 if raw_peak >= 0.95 or hp_peak >= 1.2 else 0.0
            quiet_penalty = 10.0 if hp_peak < 0.08 else 0.0
            score = float(ev["snr_db"]) + 0.35 * float(ev["decay_db"]) - clip_penalty - quiet_penalty
            candidates.append(
                dict(
                    fruit_id=m["fruit_id"],
                    label=m["label"],
                    class_id=class_id,
                    file=jf.stem,
                    onset=o,
                    snr_db=float(ev["snr_db"]),
                    decay_db=float(ev["decay_db"]),
                    raw_peak=round(raw_peak, 4),
                    hp_peak=round(hp_peak, 4),
                    quality_score=round(score, 3),
                    wave=w_norm,
                )
            )
    if len(candidates) < top_k:
        raise ValueError(f"{folder.name}: only {len(candidates)} candidates, need {top_k}")
    candidates.sort(key=lambda r: r["quality_score"], reverse=True)
    selected = candidates[:top_k]
    dropped = candidates[top_k:]
    return selected, dropped


def read_embedded_tflite(path: Path, symbol: str) -> bytes:
    text = path.read_text()
    data = text.split(symbol + "[")[1].split("{")[1].split("}")[0]
    blob = bytes(map(int, re.findall(r"\d+", data)))
    return zlib.decompress(blob)


def fmt_uint8_array(data: bytes, cols: int = 12) -> str:
    lines = []
    for i in range(0, len(data), cols):
        lines.append(",".join(str(b) for b in data[i : i + cols]))
    return ",\n".join(lines)


def update_firmware_headers(fw_dir: Path, raw0: bytes, blob0: bytes, raw1: bytes, blob1: bytes):
    sha0 = hashlib.sha256(raw0).digest()
    sha1 = hashlib.sha256(raw1).digest()

    # 1. assets.h
    assets_h = fw_dir / "assets.h"
    h_text = assets_h.read_text()
    h_text = re.sub(
        r"constexpr unsigned kRawModelSize=\d+,kModelBlobSize=\d+;",
        f"constexpr unsigned kRawModelSize={len(raw0)},kModelBlobSize={len(blob0)};",
        h_text,
    )
    assets_h.write_text(h_text)

    # 2. assets.cpp (keep DSP tables after kModelSha intact)
    assets_cpp = fw_dir / "assets.cpp"
    cpp_text = assets_cpp.read_text()
    marker = "const float kWindow[512]="
    tail_idx = cpp_text.index(marker)
    tail = cpp_text[tail_idx:]
    new_cpp = (
        '#include "assets.h"\n'
        "namespace coco_resume {\n"
        f"const uint8_t kModelBlob[{len(blob0)}]={{{fmt_uint8_array(blob0, 12)}}};\n"
        f"const uint8_t kModelSha[32]={{{fmt_uint8_array(sha0, 12)}}};\n"
        + tail
    )
    assets_cpp.write_text(new_cpp)

    # 3. legacy_weights.h
    legacy_h = fw_dir / "legacy_weights.h"
    new_legacy = (
        "#pragma once\n"
        "#include <cstdint>\n"
        "// Core 0 partner model: DS8k FP32 (lossless zlib + SHA-256)\n"
        "namespace dual {\n"
        f"constexpr unsigned kBytes={len(raw1)};\n"
        "constexpr uint8_t kDigest[] = {\n"
        f"{fmt_uint8_array(sha1, 20)},\n"
        "};\n"
        "constexpr uint8_t kPacked[] = {\n"
        f"{fmt_uint8_array(blob1, 20)},\n"
        "};\n"
        "}\n"
    )
    legacy_h.write_text(new_legacy)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ble-dir", type=Path, default=Path("/Users/billy2204/Documents/CoCoNac/training/recordings/ble"))
    p.add_argument("--fw-dir", type=Path, default=Path("/Users/billy2204/Documents/CoCoNac/hardware/firmware/esp32s3_resume"))
    p.add_argument("--out", type=Path, default=Path("/Users/billy2204/Documents/CoCoNac/training/runs/two_fruits_200"))
    p.add_argument("--top-k", type=int, default=100)
    p.add_argument("--penalty", type=float, default=0.5)
    p.add_argument("--apply-firmware", action="store_true")
    args = p.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    non_sel, non_drop = load_and_rank_fruit(args.ble_dir / "NEW-NON-01", class_id=0, top_k=args.top_k)
    gia_sel, gia_drop = load_and_rank_fruit(args.ble_dir / "NEW-GIA-01", class_id=2, top_k=args.top_k)
    rows = non_sel + gia_sel

    print(
        f"Selected {len(non_sel)} young (dropped {len(non_drop)}) + "
        f"{len(gia_sel)} old (dropped {len(gia_drop)}) = {len(rows)} taps",
        flush=True,
    )
    fs = np.stack([logmel(r["wave"]) for r in rows]).astype(np.float32)
    y = np.array([r["class_id"] for r in rows], dtype=np.int64)
    # 3-class target with mild label smoothing (0.02) on classes 0 and 2.
    target = np.zeros((len(y), 3), dtype=float)
    for i, c in enumerate(y):
        target[i, c] = 0.98
        target[i, 2 - c] = 0.015
        target[i, 1] = 0.005
    weights = np.full(len(y), 1.0 / len(y), dtype=float)

    # 5-fold stratified CV
    idx_non = np.where(y == 0)[0]
    idx_gia = np.where(y == 2)[0]
    rng = np.random.default_rng(20261223)
    rng.shuffle(idx_non)
    rng.shuffle(idx_gia)
    folds = []
    for k in range(5):
        val_idx = np.concatenate([idx_non[k::5], idx_gia[k::5]])
        val_mask = np.zeros(len(y), dtype=bool)
        val_mask[val_idx] = True
        folds.append((~val_mask, val_mask))

    raw_models = [
        read_embedded_tflite(args.fw_dir / "assets.cpp", "kModelBlob"),
        read_embedded_tflite(args.fw_dir / "legacy_weights.h", "kPacked"),
    ]

    report = dict(
        top_k=args.top_k,
        penalty=args.penalty,
        dropped=dict(
            young=[{k: v for k, v in r.items() if k != "wave"} for r in non_drop],
            old=[{k: v for k, v in r.items() if k != "wave"} for r in gia_drop],
        ),
        models=[],
    )

    oof_all = []
    refit_all = []
    base_all = []
    exported = []

    for i, raw in enumerate(raw_models):
        x, base, ref_p = features(raw, fs)
        base_acc = float((ref_p.argmax(1) == y).mean())
        base_all.append(ref_p)

        oof = np.zeros_like(ref_p, dtype=float)
        for tr, va in folds:
            w_tr = np.full(tr.sum(), 1.0 / tr.sum(), dtype=float)
            params = fit(x[tr], base, target[tr], w_tr, penalty=args.penalty)
            oof[va] = predict(x[va], params)
        oof_acc = float((oof.argmax(1) == y).mean())
        oof_all.append(oof)

        final = fit(x, base, target, weights, penalty=args.penalty)
        new_raw = raw
        for old_m, new_m in zip(base, final):
            new_raw = patch(new_raw, old_m[:-1].T, new_m[:-1].T)
            new_raw = patch(new_raw, old_m[-1], new_m[-1])
        blob = zlib.compress(new_raw, 9)
        if zlib.decompress(blob) != new_raw:
            raise RuntimeError("Lossless zlib check failed")
        _, _, check_p = features(zlib.decompress(blob), fs)
        np.testing.assert_allclose(check_p, predict(x, final), atol=5e-6)
        refit_acc = float((check_p.argmax(1) == y).mean())
        refit_all.append(check_p)

        (args.out / f"net{i}.tflite").write_bytes(new_raw)
        (args.out / f"net{i}.zlib").write_bytes(blob)
        exported.append((new_raw, blob))
        m_info = dict(
            net=i,
            baseline_acc=round(base_acc, 4),
            cv5_acc=round(oof_acc, 4),
            refit_acc=round(refit_acc, 4),
            raw_bytes=len(new_raw),
            zlib_bytes=len(blob),
            sha256=digest(new_raw),
        )
        report["models"].append(m_info)
        print(f"net{i}: baseline={base_acc:.4f} -> 5-fold CV={oof_acc:.4f} -> refit={refit_acc:.4f} ({len(blob)}B zlib)", flush=True)

    ens_base = float((((base_all[0] + base_all[1]) / 2).argmax(1) == y).mean())
    ens_cv = float((((oof_all[0] + oof_all[1]) / 2).argmax(1) == y).mean())
    ens_refit = float((((refit_all[0] + refit_all[1]) / 2).argmax(1) == y).mean())
    report["ensemble"] = dict(
        baseline_acc=round(ens_base, 4),
        cv5_acc=round(ens_cv, 4),
        refit_acc=round(ens_refit, 4),
    )
    print(f"ENSEMBLE: baseline={ens_base:.4f} -> 5-fold CV={ens_cv:.4f} -> refit={ens_refit:.4f}", flush=True)

    np.savez_compressed(args.out / "dataset_200.npz", logmel=fs, y=y)
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")

    if args.apply_firmware:
        update_firmware_headers(args.fw_dir, exported[0][0], exported[0][1], exported[1][0], exported[1][1])
        print("UPDATED firmware assets.h, assets.cpp, legacy_weights.h", flush=True)


if __name__ == "__main__":
    main()
