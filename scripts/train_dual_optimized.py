"""Thorough RTX 3070 3-fold fruit-disjoint training & dual-core pair optimization.

Strictly follows AGENTS.md / PROPOSAL.md:
- Disjoint fruit groups on the 109 development fruits (same folds.json).
- Augmentation/calibration from training split only (never stress_only noise).
- 18 historical test fruits remain LOCKED until selection is finalized.
- Float32 only, using only TFLite Micro ops already in esp32s3_resume.ino.
"""
from __future__ import annotations
import gc, json, math, os, time
from pathlib import Path
import numpy as np
import tensorflow as tf
from sklearn.metrics import f1_score, accuracy_score
from sklearn.model_selection import train_test_split

from coco.config import AugmentationConfig
from coco.resume_frontend import logmel
from coco.augmentation import augment_waveform
from coco.preprocessing import normalize_amplitude
from coco.models.antigravity import (
    build_spatial_cnn,
    build_spatial_dscnn_s3,
    build_hybrid_spatial_s3,
)
from prepare_robust_audio import noise_bank
from research_robust_models import metric, weights

CACHE = Path("/home/billy/CoCo-training-cache/antigravity-resume-20261213")
OUT_CACHE = Path("/home/billy/CoCo-training-cache/dual-opt-20261217")
OUT_CACHE.mkdir(parents=True, exist_ok=True)
REPORT_DIR = Path("reports/dual_opt_20261217")
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def build_freq_res_cnn(
    input_shape=(40, 20, 1),
    num_classes=3,
    l2_reg=1.5e-4,
) -> tf.keras.Model:
    """Acoustic resonance 2D CNN: asymmetric (5,3) harmonic stem + residual block + GAP.
    Uses only Conv2D, DepthwiseConv2D, MaxPool2D, Add, ReLU, Mean(GAP), Dense, Softmax.
    """
    reg = tf.keras.regularizers.l2(l2_reg)
    inp = tf.keras.Input(shape=input_shape, name="log_mel_input")
    # Stem: (5,3) captures harmonic structure across adjacent mel bins
    x = tf.keras.layers.Conv2D(16, (5, 3), padding="same", use_bias=False, kernel_regularizer=reg)(inp)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.ReLU()(x)
    x = tf.keras.layers.MaxPooling2D((2, 2))(x)  # (20, 10, 16)

    # Block 2: Conv3x3(24) + Residual DW+PW
    x = tf.keras.layers.Conv2D(24, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg)(x)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.ReLU()(x)
    res = x
    y = tf.keras.layers.DepthwiseConv2D((3, 3), padding="same", use_bias=False, depthwise_regularizer=reg)(x)
    y = tf.keras.layers.BatchNormalization()(y)
    y = tf.keras.layers.ReLU()(y)
    y = tf.keras.layers.Conv2D(24, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg)(y)
    y = tf.keras.layers.BatchNormalization()(y)
    x = tf.keras.layers.Add()([res, y])
    x = tf.keras.layers.ReLU()(x)
    x = tf.keras.layers.MaxPooling2D((2, 2))(x)  # (10, 5, 24)

    # Block 3: Conv3x3(32) + Pool -> (5, 2, 32)
    x = tf.keras.layers.Conv2D(32, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg)(x)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.ReLU()(x)
    x = tf.keras.layers.MaxPooling2D((2, 2))(x)  # (5, 2, 32)

    # GlobalAveragePooling2D (compiles to TFLite MEAN) -> small, regularized head
    x = tf.keras.layers.GlobalAveragePooling2D()(x)  # (32,)
    x = tf.keras.layers.Dropout(0.25)(x)
    x = tf.keras.layers.Dense(24, activation="relu", kernel_regularizer=reg)(x)
    out = tf.keras.layers.Dense(num_classes, activation="softmax")(x)
    return tf.keras.Model(inp, out, name="coco_freq_res_cnn")


CANDIDATES = [
    ("Spatial8k_Opt", lambda: build_spatial_cnn(channels=(16, 24, 32), dense_units=32, l2_reg=1.5e-4)),
    ("Hybrid8k_Opt",  lambda: build_hybrid_spatial_s3(channels=(16, 32, 32), dense_units=32, l2_reg=1.5e-4)),
    ("DS8k_Opt",      lambda: build_spatial_dscnn_s3(channels=(16, 24, 32), dense_units=32, l2_reg=1.5e-4)),
    ("FreqRes8k",     build_freq_res_cnn),
]


def make_augmented_dataset(a, ix, seed, bank):
    rng = np.random.default_rng(seed)
    w = a["waves"][ix]
    y = a["labels"][ix]
    f = a["fruits"][ix]
    counts = np.bincount(y, minlength=3)
    target = counts.max() * 5
    # Broader SNR (10..32 dB) + time shift + gain + spectral tilt + SpecAugment
    augcfg = AugmentationConfig(
        time_shift_ms=12, snr_db_min=10, snr_db_max=32, gain_db_range=4, esc50_prob=0.6
    )
    tilt_axis = np.linspace(-1.0, 1.0, 40, dtype=np.float32)[:, None]
    xx, yy, ff = [], [], []
    for waveform, label, fruit in zip(w, y, f):
        copies = max(4, min(14, int(round((target - counts[label]) / counts[label]))))
        for j in range(copies + 1):
            z = waveform if j == 0 else normalize_amplitude(
                augment_waveform(waveform, augcfg, noise_bank=bank, rng=rng)
            )
            m = logmel(z, 8000.0)
            if j > 0:
                m = m.copy()
                # Mild spectral EQ tilt (+/- 0.35 log-mel slope) for mic/room variation
                if rng.random() < 0.5:
                    m += float(rng.uniform(-0.35, 0.35)) * tilt_axis
                # SpecAugment
                if rng.random() < 0.6:
                    fill = float(m.min())
                    fw = int(rng.integers(0, 6))
                    tw = int(rng.integers(0, 4))
                    if fw:
                        at = int(rng.integers(0, 41 - fw))
                        m[at : at + fw] = fill
                    if tw:
                        at = int(rng.integers(0, 21 - tw))
                        m[:, at : at + tw] = fill
            xx.append(m[..., None])
            yy.append(label)
            ff.append(fruit)
    x = np.array(xx, np.float32)
    y_arr = np.array(yy, np.int32)
    f_arr = np.array(ff)
    sw = weights(y_arr, f_arr)
    return x, y_arr, sw


def apply_mixup(x, y_onehot, sw, rng, alpha=0.2, prob=0.4):
    n = len(x)
    perm = rng.permutation(n)
    lam = rng.beta(alpha, alpha, size=n).astype(np.float32)
    mask = rng.random(n) < prob
    lam = np.where(mask, lam, 1.0).astype(np.float32)
    x_mix = lam[:, None, None, None] * x + (1.0 - lam[:, None, None, None]) * x[perm]
    y_mix = lam[:, None] * y_onehot + (1.0 - lam[:, None]) * y_onehot[perm]
    sw_mix = lam * sw + (1.0 - lam) * sw[perm]
    return x_mix, y_mix, sw_mix


def wrap_model(builder, mean, std, total_steps):
    core = builder()
    inp = tf.keras.Input(shape=(40, 20, 1), name="log_mel_input")
    z = tf.keras.layers.Rescaling(1.0 / std, offset=-mean / std, name="norm")(inp)
    out = core(z)
    model = tf.keras.Model(inp, out, name="opt_" + core.name)
    lr_sched = tf.keras.optimizers.schedules.CosineDecay(
        initial_learning_rate=1.5e-3, decay_steps=max(total_steps, 100), alpha=0.03
    )
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=lr_sched),
        loss=tf.keras.losses.CategoricalCrossentropy(label_smoothing=0.04),
    )
    return model


def train_one(name, builder, a, x_all, tr_ix, seed, bank, epochs=70, val_ix=None):
    tf.keras.backend.clear_session()
    tf.keras.utils.set_random_seed(seed)
    rng = np.random.default_rng(seed + 777)
    xx, yy, sw = make_augmented_dataset(a, tr_ix, seed + 100, bank)
    mean, std = float(xx.mean()), max(float(xx.std()), 1e-6)
    y_oh = tf.keras.utils.to_categorical(yy, 3).astype(np.float32)
    batch_size = 32
    steps_per_epoch = max(1, math.ceil(len(xx) / batch_size))
    model = wrap_model(builder, mean, std, epochs * steps_per_epoch)

    best_score = -1.0
    best_epoch = epochs
    best_weights = None
    no_improve = 0
    patience = 18

    for ep in range(1, epochs + 1):
        xm, ym, swm = apply_mixup(xx, y_oh, sw, rng, alpha=0.2, prob=0.4)
        model.fit(xm, ym, sample_weight=swm, batch_size=batch_size, epochs=1, verbose=0, shuffle=True)
        if val_ix is not None:
            pv = model.predict(x_all[val_ix], verbose=0)
            mv = metric(a["labels"][val_ix], a["fruits"][val_ix], a["ridges"][val_ix], pv)
            sc = mv["macro_f1"]
            if sc > best_score + 1e-4:
                best_score = sc
                best_epoch = ep
                best_weights = model.get_weights()
                no_improve = 0
            else:
                no_improve += 1
                if no_improve >= patience and ep >= 25:
                    break

    if val_ix is not None and best_weights is not None:
        model.set_weights(best_weights)
    return model, best_epoch, best_score


def fruit_oof_metrics(y_true, fruits, ridges, probs):
    return metric(y_true, fruits, ridges, probs)


def simulate_dual_session(y_true, fruits, p_primary, p_partner, n_trials=64, seed=42):
    """Exact FloatFruitSession 5-7 tap simulation on development fruits."""
    rng = np.random.default_rng(seed)
    unique_fruits = np.unique(fruits)
    # Per-class stats
    accepted_total = 0
    correct_total = 0
    wrong_total = 0
    total_trials = 0
    per_class = {c: {"trials": 0, "accepted": 0, "correct": 0, "wrong": 0} for c in range(3)}

    for f in unique_fruits:
        idx = np.flatnonzero(fruits == f)
        true_c = int(y_true[idx[0]])
        for _ in range(n_trials):
            total_trials += 1
            per_class[true_c]["trials"] += 1
            if len(idx) < 5:
                continue
            order = rng.permutation(idx)
            # Check 5 taps, then up to 7 if needed
            decided = -1
            for k in (5, 6, 7):
                if len(order) < k:
                    break
                sel = order[:k]
                pa = p_primary[sel]
                pb = p_partner[sel]
                mean_a = pa.mean(axis=0)
                mean_b = pb.mean(axis=0)
                top_a = int(np.argmax(mean_a))
                sorted_a = np.sort(mean_a)
                margin_a = sorted_a[-1] - sorted_a[-2]
                top_b = int(np.argmax(mean_b))
                votes_a = np.argmax(pa, axis=1)
                agree = float(np.mean(votes_a == top_a))
                req_agree = 1.0 if k < 7 else (6.0 / 7.0)
                if mean_a[top_a] >= 0.65 and margin_a >= 0.20 and agree >= req_agree and top_b == top_a:
                    decided = top_a
                    break
            if decided >= 0:
                accepted_total += 1
                per_class[true_c]["accepted"] += 1
                if decided == true_c:
                    correct_total += 1
                    per_class[true_c]["correct"] += 1
                else:
                    wrong_total += 1
                    per_class[true_c]["wrong"] += 1

    cov = accepted_total / max(1, total_trials)
    cond_acc = correct_total / max(1, accepted_total)
    err_all = wrong_total / max(1, total_trials)
    return {
        "coverage": round(cov, 4),
        "cond_acc": round(cond_acc, 4),
        "error_all": round(err_all, 4),
        "young_cov": round(per_class[0]["accepted"] / max(1, per_class[0]["trials"]), 4),
        "mature_cov": round(per_class[1]["accepted"] / max(1, per_class[1]["trials"]), 4),
        "old_cov": round(per_class[2]["accepted"] / max(1, per_class[2]["trials"]), 4),
    }


def main():
    gpus = tf.config.list_physical_devices("GPU")
    assert gpus, "CUDA GPU required!"
    for g in gpus:
        tf.config.experimental.set_memory_growth(g, True)

    a = np.load(CACHE / "development_events.npz", allow_pickle=True)
    nw = np.load(CACHE / "development_noise_waves.npy")
    folds = json.loads(Path("reports/portable_training/folds.json").read_text())
    groups = np.array(["CAL-040" if f == "CAL-041" else f for f in a["fruits"]])
    bank = noise_bank("training_noise", 16000)

    x_clean = np.stack([logmel(w, 8000.0) for w in a["waves"]])[..., None]
    x_noisy = np.stack([logmel(w, 8000.0) for w in nw])[..., None]

    splits = []
    for row in folds:
        outer = np.isin(a["fruits"], row["train"])
        ov = np.flatnonzero(np.isin(a["fruits"], row["validation"]))
        ids = np.unique(groups[outer])
        y_ids = np.array([a["labels"][np.flatnonzero(groups == f)[0]] for f in ids])
        ti_ids, vi_ids = train_test_split(ids, test_size=0.2, stratify=y_ids, random_state=73 + row["fold"])
        it = np.flatnonzero(outer & np.isin(groups, ti_ids))
        iv = np.flatnonzero(outer & np.isin(groups, vi_ids))
        oi = np.flatnonzero(outer)
        assert not (set(groups[it]) & set(groups[iv]))
        assert not (set(groups[oi]) & set(groups[ov]))
        splits.append((row["fold"], it, iv, oi, ov))

    oof_clean = {}
    oof_noisy = {}
    summary = []
    seeds = [42, 1024]  # 2-seed average per fold for stability

    for name, builder in CANDIDATES:
        t0 = time.time()
        pc = np.zeros((len(a["labels"]), 3), np.float32)
        pn = np.zeros((len(a["labels"]), 3), np.float32)
        fold_epochs = []
        for k, it, iv, oi, ov in splits:
            # Inner early-stopping epoch selection (seed 42)
            m_in, ep, val_f1 = train_one(name, builder, a, x_clean, it, 42 + k, bank, epochs=70, val_ix=iv)
            del m_in; gc.collect()
            refit_ep = max(35, min(65, ep + 5))
            fold_epochs.append(refit_ep)
            # Refit on outer train with 2 seeds and average OOF
            p_fold_c = np.zeros((len(ov), 3), np.float32)
            p_fold_n = np.zeros((len(ov), 3), np.float32)
            for s in seeds:
                m_out, _, _ = train_one(name, builder, a, x_clean, oi, s + k, bank, epochs=refit_ep, val_ix=None)
                p_fold_c += m_out.predict(x_clean[ov], verbose=0) / len(seeds)
                p_fold_n += m_out.predict(x_noisy[ov], verbose=0) / len(seeds)
                del m_out; gc.collect()
            pc[ov] = p_fold_c
            pn[ov] = p_fold_n
            print(f"[{name}] fold {k} ep={refit_ep} (inner_f1={val_f1:.4f}) done", flush=True)

        mc = fruit_oof_metrics(a["labels"], a["fruits"], a["ridges"], pc)
        mn = fruit_oof_metrics(a["labels"], a["fruits"], a["ridges"], pn)
        score = 0.6 * mc["macro_f1"] + 0.4 * mn["macro_f1"]
        rec = {
            "name": name,
            "clean_f1": round(mc["macro_f1"], 4),
            "clean_acc": round(mc["accuracy"], 4),
            "noise_f1": round(mn["macro_f1"], 4),
            "noise_acc": round(mn["accuracy"], 4),
            "score": round(score, 4),
            "median_epochs": int(np.median(fold_epochs)),
            "seconds": round(time.time() - t0, 1),
        }
        summary.append(rec)
        oof_clean[name] = pc
        oof_noisy[name] = pn
        np.savez_compressed(OUT_CACHE / f"{name}_oof.npz", clean=pc, noisy=pn)
        print("MODEL_RESULT:", json.dumps(rec), flush=True)

    # Also load baseline Spatial8k OOF for apples-to-apples comparison
    base_pc = np.zeros((len(a["labels"]), 3), np.float32)
    base_pn = np.zeros((len(a["labels"]), 3), np.float32)
    for k in range(3):
        z = np.load(Path("reports/antigravity_resume") / f"Spatial8k_fold{k}.npz")
        base_pc[z["indices"]] = z["probabilities"]
        base_pn[z["indices"]] = z["noisy_probabilities"]
    oof_clean["Baseline_Spatial8k"] = base_pc
    oof_noisy["Baseline_Spatial8k"] = base_pn
    bmc = fruit_oof_metrics(a["labels"], a["fruits"], a["ridges"], base_pc)
    bmn = fruit_oof_metrics(a["labels"], a["fruits"], a["ridges"], base_pn)
    print(f"BASELINE Spatial8k: clean_f1={bmc['macro_f1']:.4f} noise_f1={bmn['macro_f1']:.4f}", flush=True)

    # Evaluate all dual-core pairs
    names = [n for n, _ in CANDIDATES]
    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            n1, n2 = names[i], names[j]
            avg_c = 0.5 * (oof_clean[n1] + oof_clean[n2])
            avg_n = 0.5 * (oof_noisy[n1] + oof_noisy[n2])
            mc = fruit_oof_metrics(a["labels"], a["fruits"], a["ridges"], avg_c)
            mn = fruit_oof_metrics(a["labels"], a["fruits"], a["ridges"], avg_n)
            sess_c = simulate_dual_session(a["labels"], a["fruits"], oof_clean[n1], oof_clean[n2])
            sess_n = simulate_dual_session(a["labels"], a["fruits"], oof_noisy[n1], oof_noisy[n2])
            pair_rec = {
                "pair": f"{n1} + {n2}",
                "clean_f1": round(mc["macro_f1"], 4),
                "clean_acc": round(mc["accuracy"], 4),
                "noise_f1": round(mn["macro_f1"], 4),
                "noise_acc": round(mn["accuracy"], 4),
                "score": round(0.6 * mc["macro_f1"] + 0.4 * mn["macro_f1"], 4),
                "session_clean": sess_c,
                "session_noise": sess_n,
            }
            pairs.append(pair_rec)
            print("PAIR_RESULT:", json.dumps(pair_rec), flush=True)

    pairs.sort(key=lambda r: -r["score"])
    out = {"models": summary, "pairs": pairs, "baseline_spatial8k": {"clean_f1": bmc["macro_f1"], "noise_f1": bmn["macro_f1"]}}
    (REPORT_DIR / "cv_summary.json").write_text(json.dumps(out, indent=2) + "\n")
    print("DONE. TOP PAIR:", json.dumps(pairs[0]), flush=True)


if __name__ == "__main__":
    main()
