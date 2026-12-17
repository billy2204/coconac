"""Fast, leak-free 3-fold Knowledge Distillation for Spatial8k + DS8k on RTX 3070.

- Uses exact proven augmentation from train_antigravity_resume.py (no Mixup/EQ distortion).
- Builds multi-architecture soft targets strictly inside each outer training fold.
- Trains distilled FP32 students in single fast GPU model.fit() calls.
- Evaluates 3-fold OOF (clean + 15 dB noise) and promotes only if OOF improves.
"""
from __future__ import annotations
import gc, hashlib, json, math, time, zlib
from pathlib import Path
import numpy as np, soundfile as sf
import tensorflow as tf
from scipy.special import softmax

from coco.config import PipelineConfig
from coco.datasets import discover_dataset, group_stratified_split
from coco.resume_frontend import windows_from_pcm16, logmel
from coco.models.antigravity import build_spatial_cnn, build_spatial_dscnn_s3
from train_antigravity_resume import make_train, CONFIGS
from research_robust_models import metric

CACHE = Path("/home/billy/CoCo-training-cache/antigravity-resume-20261213")
OUT = Path("/home/billy/CoCo-training-cache/kd-dual-20261217")
OUT.mkdir(parents=True, exist_ok=True)


def build_student(kind: str, mean: float, std: float, total_steps: int, lr: float = 1.2e-3):
    core = build_spatial_cnn() if kind == "spatial" else build_spatial_dscnn_s3()
    inp = tf.keras.Input(shape=(40, 20, 1), name="log_mel_input")
    z = tf.keras.layers.Rescaling(1.0 / std, offset=-mean / std, name="norm")(inp)
    out = core(z)
    m = tf.keras.Model(inp, out, name=f"kd_{kind}")
    sched = tf.keras.optimizers.schedules.CosineDecay(lr, max(total_steps, 100), alpha=0.05)
    m.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=sched),
        loss=tf.keras.losses.CategoricalCrossentropy(),
    )
    return m


def fit_kd(kind: str, xx: np.ndarray, y_int: np.ndarray, sw: np.ndarray,
           soft_targets: np.ndarray | None, seed: int, epochs: int, alpha_kd: float = 0.35):
    tf.keras.backend.clear_session()
    tf.keras.utils.set_random_seed(seed)
    mean, std = float(xx.mean()), max(float(xx.std()), 1e-6)
    y_oh = tf.keras.utils.to_categorical(y_int, 3).astype(np.float32)
    y_target = y_oh if soft_targets is None else ((1.0 - alpha_kd) * y_oh + alpha_kd * soft_targets)
    steps = max(1, math.ceil(len(xx) / 32)) * epochs
    m = build_student(kind, mean, std, steps)
    m.fit(xx, y_target, sample_weight=sw, batch_size=32, epochs=epochs, verbose=0, shuffle=True)
    return m


def main():
    gpus = tf.config.list_physical_devices("GPU")
    assert gpus
    for g in gpus:
        tf.config.experimental.set_memory_growth(g, True)

    t0 = time.time()
    dev = np.load(CACHE / "development_events.npz", allow_pickle=True)
    nw = np.load(CACHE / "development_noise_waves.npy")
    folds = json.loads(Path("reports/portable_training/folds.json").read_text())

    x_clean = np.stack([logmel(w, 8000.0) for w in dev["waves"]])[..., None]
    x_noisy = np.stack([logmel(w, 8000.0) for w in nw])[..., None]
    sp_conf = [c for c in CONFIGS if c["name"] == "Spatial8k"][0]

    # Baseline OOF for comparison
    R = Path("reports/antigravity_resume")
    base_sp_c = np.zeros((len(dev["labels"]), 3), np.float32)
    base_sp_n = np.zeros((len(dev["labels"]), 3), np.float32)
    base_ds_c = np.zeros((len(dev["labels"]), 3), np.float32)
    base_ds_n = np.zeros((len(dev["labels"]), 3), np.float32)
    for k in range(3):
        z1 = np.load(R / f"Spatial8k_fold{k}.npz")
        z2 = np.load(R / f"DS8k_fold{k}.npz")
        base_sp_c[z1["indices"]] = z1["probabilities"]
        base_sp_n[z1["indices"]] = z1["noisy_probabilities"]
        base_ds_c[z2["indices"]] = z2["probabilities"]
        base_ds_n[z2["indices"]] = z2["noisy_probabilities"]

    kd_sp_c = np.zeros_like(base_sp_c)
    kd_sp_n = np.zeros_like(base_sp_n)
    kd_ds_c = np.zeros_like(base_ds_c)
    kd_ds_n = np.zeros_like(base_ds_n)

    for row in folds:
        k = row["fold"]
        oi = np.flatnonzero(np.isin(dev["fruits"], row["train"]))
        ov = np.flatnonzero(np.isin(dev["fruits"], row["validation"]))
        # Generate augmented training set ONCE for this fold
        xx, yy, sw = make_train(dev, oi, sp_conf, seed=142 + k)

        # Teacher ensemble strictly on oi: 2 seeds Spatial8k + 1 seed DS8k (supervised)
        t_probs = np.zeros((len(xx), 3), np.float32)
        for kind, sd, ep in [("spatial", 42 + k, 32), ("spatial", 2026 + k, 32), ("ds", 77 + k, 32)]:
            tm = fit_kd(kind, xx, yy, sw, None, seed=sd, epochs=ep)
            t_probs += tm.predict(xx, batch_size=128, verbose=0) / 3.0
            del tm; gc.collect()

        # Temperature-softened teacher targets (T = 2.0)
        soft = softmax(np.log(np.clip(t_probs, 1e-7, 1.0)) / 2.0, axis=1).astype(np.float32)

        # Train distilled students (Spatial8k_KD and DS8k_KD)
        m_sp = fit_kd("spatial", xx, yy, sw, soft, seed=314 + k, epochs=32, alpha_kd=0.35)
        kd_sp_c[ov] = m_sp.predict(x_clean[ov], verbose=0)
        kd_sp_n[ov] = m_sp.predict(x_noisy[ov], verbose=0)
        del m_sp; gc.collect()

        m_ds = fit_kd("ds", xx, yy, sw, soft, seed=314 + k, epochs=32, alpha_kd=0.35)
        kd_ds_c[ov] = m_ds.predict(x_clean[ov], verbose=0)
        kd_ds_n[ov] = m_ds.predict(x_noisy[ov], verbose=0)
        del m_ds; gc.collect()

        print(f"Fold {k} KD done ({time.time()-t0:.1f}s)", flush=True)

    def show(tag, pc, pn):
        mc = metric(dev["labels"], dev["fruits"], dev["ridges"], pc)
        mn = metric(dev["labels"], dev["fruits"], dev["ridges"], pn)
        sc = 0.6 * mc["macro_f1"] + 0.4 * mn["macro_f1"]
        print(f"{tag:24s} | clean_f1={mc['macro_f1']:.4f} acc={mc['accuracy']:.4f} | noise_f1={mn['macro_f1']:.4f} acc={mn['accuracy']:.4f} | score={sc:.4f}", flush=True)
        return sc, mc, mn

    s_base_sp, _, _ = show("Baseline Spatial8k", base_sp_c, base_sp_n)
    s_base_ds, _, _ = show("Baseline DS8k", base_ds_c, base_ds_n)
    s_base_pr, _, _ = show("Baseline Pair 50/50", 0.5*(base_sp_c+base_ds_c), 0.5*(base_sp_n+base_ds_n))

    s_kd_sp, _, _ = show("Distilled Spatial8k_KD", kd_sp_c, kd_sp_n)
    s_kd_ds, _, _ = show("Distilled DS8k_KD", kd_ds_c, kd_ds_n)
    s_kd_pr, _, _ = show("Distilled Pair 50/50", 0.5*(kd_sp_c+kd_ds_c), 0.5*(kd_sp_n+kd_ds_n))
    s_mix_pr, _, _ = show("BaseSp8k + DS8k_KD", 0.5*(base_sp_c+kd_ds_c), 0.5*(base_sp_n+kd_ds_n))

    np.savez_compressed(OUT / "kd_oof.npz", kd_sp_c=kd_sp_c, kd_sp_n=kd_sp_n, kd_ds_c=kd_ds_c, kd_ds_n=kd_ds_n)

    # Decide which final models to train on full 109 dev fruits & export
    best_pair = max(
        [("base_sp+base_ds", s_base_pr), ("kd_sp+kd_ds", s_kd_pr), ("base_sp+kd_ds", s_mix_pr)],
        key=lambda kv: kv[1],
    )
    print("SELECTED_PAIR:", best_pair, flush=True)

    # Train final full-dev distilled models if selected
    if best_pair[0] != "base_sp+base_ds":
        ix_all = np.arange(len(dev["labels"]))
        xx, yy, sw = make_train(dev, ix_all, sp_conf, seed=999)
        t_probs = np.zeros((len(xx), 3), np.float32)
        for kind, sd, ep in [("spatial", 42, 32), ("spatial", 2026, 32), ("ds", 77, 32)]:
            tm = fit_kd(kind, xx, yy, sw, None, seed=sd, epochs=ep)
            t_probs += tm.predict(xx, batch_size=128, verbose=0) / 3.0
            del tm; gc.collect()
        soft = softmax(np.log(np.clip(t_probs, 1e-7, 1.0)) / 2.0, axis=1).astype(np.float32)

        def export_model(kind, fname):
            m = fit_kd(kind, xx, yy, sw, soft, seed=314, epochs=32, alpha_kd=0.35)
            tb = tf.lite.TFLiteConverter.from_keras_model(m).convert()
            (OUT / fname).write_bytes(tb)
            del m; gc.collect()
            return tb

        ds_bytes = export_model("ds", "ds8k_kd_float32.tflite")
        sp_bytes = export_model("spatial", "spatial8k_kd_float32.tflite") if best_pair[0] == "kd_sp+kd_ds" else Path("artifacts/antigravity_resume/model_float32.tflite").read_bytes()

        # Check once on 18 held-out historical test fruits
        cfg = PipelineConfig.from_yaml("artifacts/ensemble/config.yaml")
        _, _, te = group_stratified_split(discover_dataset(cfg.paths.metadata_csv, cfg.paths.raw_dir), cfg.split)
        W, Y, F, RID = [], [], [], []
        for r in te.itertuples():
            pcm, sr = sf.read(r.filepath, dtype="int16")
            wins, _ = windows_from_pcm16(pcm)
            for w in wins:
                W.append(w); Y.append(int(r.label)); F.append(str(r.coconut_id)); RID.append(Path(r.filepath).name)
        x_te = np.stack([logmel(w, 8000.0) for w in W])[..., None]
        Y, F, RID = np.array(Y), np.array(F), np.array(RID)

        def run_tfl(tb, X):
            it = tf.lite.Interpreter(model_content=tb)
            it.allocate_tensors()
            ii, oi = it.get_input_details()[0]["index"], it.get_output_details()[0]["index"]
            out = np.zeros((len(X), 3), np.float32)
            for i, v in enumerate(X):
                it.set_tensor(ii, v.reshape(1, 40, 20, 1))
                it.invoke()
                out[i] = it.get_tensor(oi)[0]
            return out

        p1 = run_tfl(sp_bytes, x_te)
        p2 = run_tfl(ds_bytes, x_te)
        print("HELD-OUT 18 FRUITS:")
        print("  Core1:", metric(Y, F, RID, p1))
        print("  Core0:", metric(Y, F, RID, p2))
        print("  Pair: ", metric(Y, F, RID, 0.5 * (p1 + p2)))

        # Write Core 0 legacy_weights.h
        packed = zlib.compress(ds_bytes, 9)
        digest = hashlib.sha256(ds_bytes).digest()
        def arr(name, b):
            return "constexpr uint8_t " + name + "[] = {\n" + "".join(",".join(str(i) for i in b[k:k+20]) + ",\n" for k in range(0, len(b), 20)) + "};\n"
        hdr = "#pragma once\n#include <cstdint>\n// Core 0 partner model: DS8k_KD FP32 (lossless zlib + SHA-256)\nnamespace dual {\n" + f"constexpr unsigned kBytes={len(ds_bytes)};\n" + arr("kDigest", digest) + arr("kPacked", packed) + "}\n"
        (OUT / "legacy_weights.h").write_text(hdr)
        print(f"Exported DS8k_KD header: raw={len(ds_bytes)} packed={len(packed)} sha={digest.hex()}", flush=True)
        (OUT / "selection.json").write_text(json.dumps({"selected": best_pair[0], "score": best_pair[1]}, indent=2) + "\n")

    print(f"TOTAL TIME: {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
