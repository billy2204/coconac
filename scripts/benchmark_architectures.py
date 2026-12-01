"""Compare four compact architectures on identical grouped CV folds, refit winner, export int8.

The historical test is exploratory and is opened only after architecture/epochs are fixed.
"""

import argparse
import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf
import yaml
from sklearn.model_selection import StratifiedKFold

from coco.augmentation import augment_waveform
from coco.config import PipelineConfig
from coco.datasets import (
    discover_dataset,
    group_stratified_split,
    verify_no_group_leakage,
)
from coco.evaluation import (
    compute_metrics,
    evaluate_fruit_level,
    plot_confusion_matrices,
)
from coco.export_tflite import (
    compare_keras_and_tflite,
    export_c_array,
    export_tflite_float32,
    export_tflite_int8,
    inspect_tflite_model,
    run_tflite_inference,
)
from coco.features import extract_log_mel
from coco.models.alternatives import ARCHITECTURES, build_alternative
from coco.models.cnn import MacroF1EarlyStopping, compute_balanced_class_weights
from coco.pipeline import _extract_split_arrays


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--epochs", type=int, default=100)
    args = ap.parse_args()
    gpus = tf.config.list_physical_devices("GPU")
    if not gpus:
        raise RuntimeError("Run on Windows WSL GPU")
    for g in gpus:
        tf.config.experimental.set_memory_growth(g, True)
    tf.config.threading.set_intra_op_parallelism_threads(4)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    cfg = PipelineConfig.from_yaml("artifacts/ensemble/config.yaml")
    out = Path("artifacts/architecture_search")
    rep = Path("reports/architecture_search")
    out.mkdir(parents=True, exist_ok=True)
    rep.mkdir(parents=True, exist_ok=True)
    train, val, test = group_stratified_split(
        discover_dataset(cfg.paths.metadata_csv, cfg.paths.raw_dir), cfg.split
    )
    verify_no_group_leakage([train, val, test])
    dev = pd.concat([train, val], ignore_index=True)
    manifest = []
    for name, part in [("development", dev), ("test", test)]:
        for row in part.itertuples():
            manifest.append(
                {
                    "split": name,
                    "coconut_id": row.coconut_id,
                    "label": int(row.label),
                    "filepath": row.filepath,
                    "sha256": hashlib.sha256(
                        Path(row.filepath).read_bytes()
                    ).hexdigest(),
                }
            )
    (rep / "split_manifest.json").write_text(json.dumps(manifest, indent=2))
    waves, _, clean, labels = _extract_split_arrays(dev, cfg)
    xs = [clean]
    for k in range(4):
        rng = np.random.default_rng(100 + k)
        xs.append(
            np.stack(
                [
                    extract_log_mel(
                        augment_waveform(
                            w, cfg.augmentation, sr=cfg.audio.sample_rate, rng=rng
                        ),
                        sr=cfg.audio.sample_rate,
                        cfg=cfg.features,
                    )
                    for w in waves
                ]
            )[..., None]
        )
    x = np.concatenate(xs)
    y = np.tile(labels, 5)
    fruit = dev.groupby("coconut_id", as_index=False).label.first()
    results = []
    groups = []
    for fold, (ti, vi) in enumerate(
        StratifiedKFold(3, shuffle=True, random_state=42).split(fruit, fruit.label)
    ):
        tids = set(fruit.iloc[ti].coconut_id)
        vids = set(fruit.iloc[vi].coconut_id)
        assert not tids & vids
        groups.append({"fold": fold, "train": sorted(tids), "validation": sorted(vids)})
        mask = np.tile(dev.coconut_id.isin(tids).to_numpy(), 5)
        vmask = dev.coconut_id.isin(vids).to_numpy()
        for architecture in ARCHITECTURES:
            tf.keras.backend.clear_session()
            tf.keras.utils.set_random_seed(42)
            m = build_alternative(
                architecture,
                input_mean=float(x[mask].mean()),
                input_std=float(x[mask].std()),
            )
            cb = MacroF1EarlyStopping(clean[vmask], labels[vmask], patience=18)
            print("CV", fold, architecture, flush=True)
            started = time.perf_counter()
            m.fit(
                x[mask],
                y[mask],
                validation_data=(clean[vmask], labels[vmask]),
                epochs=args.epochs,
                batch_size=32,
                class_weight=compute_balanced_class_weights(y[mask], 3),
                callbacks=[
                    cb,
                    tf.keras.callbacks.ReduceLROnPlateau(
                        monitor="val_loss", factor=0.5, patience=8, min_lr=1e-5
                    ),
                ],
                verbose=0,
            )
            probs = m.predict(clean[vmask], verbose=0)
            metrics = compute_metrics(labels[vmask], probs.argmax(1), cfg.class_names())
            results.append(
                {
                    "fold": fold,
                    "architecture": architecture,
                    "macro_f1": metrics["macro_f1"],
                    "accuracy": metrics["accuracy"],
                    "best_epoch": cb.best_epoch,
                    "parameters": m.count_params(),
                    "seconds": time.perf_counter() - started,
                }
            )
            np.savez_compressed(
                rep / f"{architecture}_fold{fold}_oof.npz",
                labels=labels[vmask],
                probabilities=probs,
                fruits=dev.coconut_id.to_numpy()[vmask],
            )
            (rep / "cv_results.json").write_text(json.dumps(results, indent=2))
            print(results[-1], flush=True)
    averages = {
        a: float(np.mean([r["macro_f1"] for r in results if r["architecture"] == a]))
        for a in ARCHITECTURES
    }
    winner = max(averages, key=averages.get)
    epochs = int(
        np.median([r["best_epoch"] for r in results if r["architecture"] == winner])
    )
    selection = {
        "architecture": winner,
        "epochs": epochs,
        "seeds": [42, 17, 73],
        "cv_means": averages,
        "folds": groups,
        "selection": "Mean grouped development macro-F1; refit epochs median best fold epoch. Test not used for selection.",
    }
    (rep / "selection.json").write_text(json.dumps(selection, indent=2))
    print("SELECTED", selection, flush=True)
    members = []
    for seed in selection["seeds"]:
        tf.keras.utils.set_random_seed(seed)
        m = build_alternative(
            winner, input_mean=float(x.mean()), input_std=float(x.std())
        )
        m.name = f"{winner}_{seed}"
        m.fit(
            x,
            y,
            epochs=epochs,
            batch_size=32,
            class_weight=compute_balanced_class_weights(y, 3),
            verbose=0,
        )
        members.append(m)
        print("Refit", seed, flush=True)
    inp = tf.keras.Input(shape=clean.shape[1:], name="log_mel_input")
    model = tf.keras.Model(
        inp,
        tf.keras.layers.Average()([m(inp, training=False) for m in members]),
        name="coco_alternative_ensemble",
    )
    model.save(out / "cnn_model.keras")
    fp = export_tflite_float32(model, out / "model_float32.tflite")
    ip = export_tflite_int8(
        model, clean, out / "model_int8.tflite", num_rep_samples=len(clean)
    )
    _, _, xt, yt = _extract_split_arrays(test, cfg)
    pk = model.predict(xt, verbose=0)
    pf, lf = run_tflite_inference(fp, xt)
    pi, li = run_tflite_inference(ip, xt)
    old, lo = run_tflite_inference("artifacts/ensemble/model_int8.tflite", xt)
    metrics = {
        name: compute_metrics(yt, p.argmax(1), cfg.class_names())
        for name, p in [
            ("Keras", pk),
            ("TFLite float32", pf),
            ("TFLite int8", pi),
            ("Current ensemble int8", old),
        ]
    }
    q = inspect_tflite_model(ip)
    q["comparison"] = compare_keras_and_tflite(pk, pi)
    q["accuracy_drop_percentage_points"] = 100 * (
        metrics["Keras"]["accuracy"] - metrics["TFLite int8"]["accuracy"]
    )
    q["macro_f1_drop"] = (
        metrics["Keras"]["macro_f1"] - metrics["TFLite int8"]["macro_f1"]
    )
    it = tf.lite.Interpreter(model_path=str(ip))
    it.allocate_tensors()
    q["float_tensors"] = [
        d["name"]
        for d in it.get_tensor_details()
        if np.issubdtype(d["dtype"], np.floating)
    ]
    q["input_dtype"] = str(it.get_input_details()[0]["dtype"])
    q["output_dtype"] = str(it.get_output_details()[0]["dtype"])
    q["operators"] = sorted(
        {op["op_name"] for op in it._get_ops_details() if op["op_name"] != "DELEGATE"}
    )
    q["host_latency_ms"] = {"float32": lf, "int8": li, "current_ensemble_int8": lo}
    fruit_metrics = {
        name: evaluate_fruit_level(test.coconut_id.to_numpy(), yt, p, cfg.class_names())
        for name, p in [("New int8", pi), ("Current int8", old)]
    }
    gates = {
        "integer_only": not q["float_tensors"],
        "flash_under_100kib": q["file_kb"] <= 100,
        "accuracy_drop_under_2pp": q["accuracy_drop_percentage_points"] <= 2,
        "macro_f1_drop_under_002": q["macro_f1_drop"] <= 0.02,
        "improves_current_macro_f1": metrics["TFLite int8"]["macro_f1"]
        > metrics["Current ensemble int8"]["macro_f1"],
    }
    summary = {
        "selection": selection,
        "cv_results": results,
        "models": metrics,
        "fruit_level": fruit_metrics,
        "quantization": q,
        "gates": gates,
        "parameters": model.count_params(),
        "config": asdict(cfg),
        "environment": {
            "tensorflow": tf.__version__,
            "gpu": tf.config.experimental.get_device_details(gpus[0]).get(
                "device_name"
            ),
        },
        "limitations": [
            "Exploratory historical test reused across model development; external confirmation needed.",
            "Only one premature fruit in test; 18 fruits and 54 recordings total.",
            "No measured ESP32 latency or arena requirement.",
        ],
    }
    (rep / "evaluation_summary.json").write_text(json.dumps(summary, indent=2))
    (out / "config.yaml").write_text(yaml.safe_dump(asdict(cfg), sort_keys=False))
    np.savez_compressed(
        out / "verification_vectors.npz",
        inputs=xt[:6],
        keras_probs=pk[:6],
        int8_probs=pi[:6],
    )
    export_c_array(ip, out / "esp32/model_data.h", out / "esp32/model_data.cc")
    plot_confusion_matrices(metrics, cfg.class_names(), rep / "confusion_matrices.png")
    lines = [
        "# Architecture comparison",
        "",
        f"Selected {winner}; mean grouped CV macro-F1 {averages[winner]:.4f}; refit {epochs} epochs at seeds 42, 17, 73.",
        "",
        "| Architecture | Mean CV macro-F1 |",
        "|---|---:|",
    ]
    lines += [f"| {a} | {score:.4f} |" for a, score in averages.items()]
    lines += ["", "| Model | Test accuracy | Test macro-F1 |", "|---|---:|---:|"]
    lines += [
        f"| {name} | {r['accuracy']:.4f} | {r['macro_f1']:.4f} |"
        for name, r in metrics.items()
    ]
    lines += [
        "",
        f"Int8 {q['file_kb']:.2f} KiB; {model.count_params()} parameters; macro-F1 quantization drop {q['macro_f1_drop']:.4f}.",
        f"Checks: {gates}",
        "",
    ] + summary["limitations"]
    (rep / "evaluation_report.md").write_text("\n".join(lines) + "\n")
    print("FINAL", metrics, q, gates, flush=True)


if __name__ == "__main__":
    main()
