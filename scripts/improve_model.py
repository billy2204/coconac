"""Validation-only search on Windows/WSL GPU, then held-out evaluation and int8 export."""

import argparse
import hashlib
import json
import platform
from dataclasses import asdict
from pathlib import Path

import numpy as np
import tensorflow as tf
import yaml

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
    plot_training_history,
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
from coco.models.cnn import train_cnn
from coco.pipeline import _extract_split_arrays


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--output", default="artifacts/improved")
    ap.add_argument("--reports", default="reports/improved")
    ap.add_argument("--allow-cpu", action="store_true")
    args = ap.parse_args()
    gpus = tf.config.list_physical_devices("GPU")
    if not gpus and not args.allow_cpu:
        raise RuntimeError("CUDA GPU required; run inside Windows WSL.")
    for gpu in gpus:
        tf.config.experimental.set_memory_growth(gpu, True)
    tf.config.threading.set_intra_op_parallelism_threads(4)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    print("Devices:", gpus, flush=True)
    cfg = PipelineConfig.from_yaml(args.config)
    out = Path(args.output)
    rep = Path(args.reports)
    out.mkdir(parents=True, exist_ok=True)
    rep.mkdir(parents=True, exist_ok=True)
    df = discover_dataset(
        cfg.paths.metadata_csv, cfg.paths.raw_dir, cfg.training.num_classes
    )
    splits = group_stratified_split(df, cfg.split)
    verify_no_group_leakage(splits)
    manifest = []
    for name, part in zip(("train", "validation", "test"), splits):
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
    train, val, test = splits
    print("Extracting train and validation", flush=True)
    waves, _, xc, yc = _extract_split_arrays(train, cfg)
    _, _, xv, yv = _extract_split_arrays(val, cfg)
    cfg.augmentation.snr_db_min = 30.0
    cfg.augmentation.snr_db_max = 45.0
    cfg.augmentation.time_shift_ms = 5.0
    cfg.augmentation.gain_db_range = 1.5
    rng = np.random.default_rng(42)
    xs = [xc]
    ys = [yc]
    for _ in range(4):
        xa = np.stack(
            [
                extract_log_mel(
                    augment_waveform(
                        w, cfg.augmentation, sr=cfg.audio.sample_rate, rng=rng
                    ),
                    cfg=cfg.features,
                )
                for w in waves
            ]
        )[..., None]
        xs.append(xa)
        ys.append(yc)
    x = np.concatenate(xs)
    y = np.concatenate(ys)
    candidates = []
    ref = Path("artifacts/cnn_model.keras")
    if ref.exists():
        m = tf.keras.models.load_model(ref)
        p = m.predict(xv, verbose=0)
        score = compute_metrics(yv, p.argmax(1), cfg.class_names())
        loss = float(-np.log(np.maximum(p[np.arange(len(yv)), yv], 1e-7)).mean())
        m.save(out / "reference.keras")
        candidates.append(
            {
                "name": "reference",
                "val_macro_f1": score["macro_f1"],
                "val_loss": loss,
                "params": m.count_params(),
            }
        )
    for head, seed in [
        ("gap", 42),
        ("spectral", 42),
        ("spectral", 17),
        ("spectral", 73),
    ]:
        tf.keras.backend.clear_session()
        name = f"{head}_seed{seed}"
        print("Training", name, flush=True)
        m, hist = train_cnn(
            x,
            y,
            xv,
            yv,
            num_classes=cfg.training.num_classes,
            channels=(8, 16, 32),
            dropout_rate=0.3,
            learning_rate=0.0007,
            epochs=120,
            patience=25,
            batch_size=32,
            seed=seed,
            head=head,
            normalize_input=True,
        )
        p = m.predict(xv, verbose=0)
        score = compute_metrics(yv, p.argmax(1), cfg.class_names())
        loss = float(-np.log(np.maximum(p[np.arange(len(yv)), yv], 1e-7)).mean())
        m.save(out / f"{name}.keras")
        (rep / f"{name}_history.json").write_text(json.dumps(hist, indent=2))
        plot_training_history(hist, rep / f"{name}_history.png")
        candidates.append(
            {
                "name": name,
                "val_macro_f1": score["macro_f1"],
                "val_loss": loss,
                "params": m.count_params(),
                "epochs": len(hist["loss"]),
            }
        )
        (rep / "candidates.json").write_text(json.dumps(candidates, indent=2))
        print(candidates[-1], flush=True)
    best = max(candidates, key=lambda c: (c["val_macro_f1"], -c["val_loss"]))
    print("Selected using validation only:", best, flush=True)
    m = tf.keras.models.load_model(out / f"{best['name']}.keras")
    m.save(out / "cnn_model.keras")
    indices = []
    for label in range(cfg.training.num_classes):
        ids = np.flatnonzero(yc == label)
        indices.extend(rng.choice(ids, min(len(ids), 70), replace=False))
    fp = export_tflite_float32(m, out / "model_float32.tflite")
    ip = export_tflite_int8(
        m, xc[indices], out / "model_int8.tflite", num_rep_samples=len(indices)
    )
    # Open held-out test only after model selection and calibration.
    _, _, xt, yt = _extract_split_arrays(test, cfg)
    pk = m.predict(xt, verbose=0)
    pf, lf = run_tflite_inference(fp, xt)
    pi, li = run_tflite_inference(ip, xt)
    metrics = {
        name: compute_metrics(yt, p.argmax(1), cfg.class_names())
        for name, p in [("Keras", pk), ("TFLite float32", pf), ("TFLite int8", pi)]
    }
    if ref.exists():
        baseline = tf.keras.models.load_model(ref)
        baseline_probs = baseline.predict(xt, verbose=0)
        metrics["Reference Keras"] = compute_metrics(
            yt, baseline_probs.argmax(1), cfg.class_names()
        )
        baseline_int8, _ = run_tflite_inference("artifacts/model_int8.tflite", xt)
        metrics["Reference int8"] = compute_metrics(
            yt, baseline_int8.argmax(1), cfg.class_names()
        )
    fruit = {
        name: evaluate_fruit_level(test.coconut_id.to_numpy(), yt, p, cfg.class_names())
        for name, p in [("Keras", pk), ("TFLite int8", pi)]
    }
    q = inspect_tflite_model(ip)
    interpreter = tf.lite.Interpreter(model_path=str(ip))
    interpreter.allocate_tensors()
    q["float_tensors"] = [
        d["name"]
        for d in interpreter.get_tensor_details()
        if np.issubdtype(d["dtype"], np.floating)
    ]
    q["operators"] = sorted({op["op_name"] for op in interpreter._get_ops_details()})
    q["input_dtype"] = str(interpreter.get_input_details()[0]["dtype"])
    q["output_dtype"] = str(interpreter.get_output_details()[0]["dtype"])
    q["comparison"] = compare_keras_and_tflite(pk, pi)
    q["fp32_comparison"] = compare_keras_and_tflite(pk, pf)
    q["accuracy_drop_percentage_points"] = 100 * (
        metrics["Keras"]["accuracy"] - metrics["TFLite int8"]["accuracy"]
    )
    q["host_latency_ms"] = {"float32": lf, "int8": li}
    q["c_array"] = export_c_array(
        ip, out / "esp32/model_data.h", out / "esp32/model_data.cc"
    )
    summary = {
        "selected": best,
        "candidates": candidates,
        "models": metrics,
        "fruit_level_test": fruit,
        "quantization": q,
        "environment": {
            "platform": platform.platform(),
            "tensorflow": tf.__version__,
            "devices": [str(g) for g in gpus],
        },
        "config": asdict(cfg),
        "limitations": [
            "Only 8 premature fruits; one in validation and one in test.",
            "Single dataset/microphone; no measured ESP32 latency or tensor arena.",
            "Augmentations are not additional independent fruits.",
        ],
    }
    (rep / "evaluation_summary.json").write_text(json.dumps(summary, indent=2))
    plot_confusion_matrices(metrics, cfg.class_names(), rep / "confusion_matrices.png")
    (out / "config.yaml").write_text(yaml.safe_dump(asdict(cfg), sort_keys=False))
    np.savez_compressed(
        out / "verification_vectors.npz",
        inputs=xt[:6],
        keras_probs=pk[:6],
        int8_probs=pi[:6],
    )
    assert not q["float_tensors"], "Export contains float tensors"
    assert q["file_kb"] <= cfg.training.max_tflite_kb, "Flash budget exceeded"
    assert q["accuracy_drop_percentage_points"] <= cfg.training.max_quant_drop_pct, (
        "Quantization drop exceeded"
    )
    lines = [
        "# Improved CoCo evaluation",
        "",
        f"Selected on validation: `{best['name']}` (macro-F1 {best['val_macro_f1']:.4f}).",
        "",
        "| Model | Test accuracy | Macro-F1 |",
        "|---|---:|---:|",
    ]
    for name, result in metrics.items():
        lines.append(
            f"| {name} | {result['accuracy']:.4f} | {result['macro_f1']:.4f} |"
        )
    lines.extend(
        [
            "",
            f"Full int8: {q['file_kb']:.2f} KiB; accuracy drop {q['accuracy_drop_percentage_points']:.3f} percentage points.",
            f"Operators: {', '.join(q['operators'])}.",
            "",
            "Trained on Windows RTX 3070 through Ubuntu WSL. Calibration uses training recordings only.",
            "",
        ]
    )
    lines.extend(summary["limitations"])
    (rep / "evaluation_report.md").write_text("\n".join(lines) + "\n")
    print(
        "RESULT",
        best,
        metrics["TFLite int8"]["accuracy"],
        metrics["TFLite int8"]["macro_f1"],
        q,
        flush=True,
    )


if __name__ == "__main__":
    main()
