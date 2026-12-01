"""Choose architecture with grouped development CV, refit, and evaluate frozen test."""

import json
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
from coco.models.cnn import build_small_cnn, compute_balanced_class_weights, train_cnn
from coco.pipeline import _extract_split_arrays


def main():
    gpus = tf.config.list_physical_devices("GPU")
    if not gpus:
        raise RuntimeError("Run on Windows WSL CUDA GPU")
    for g in gpus:
        tf.config.experimental.set_memory_growth(g, True)
    tf.config.threading.set_intra_op_parallelism_threads(4)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    cfg = PipelineConfig.from_yaml("configs/default.yaml")
    cfg.augmentation.snr_db_min = 30
    cfg.augmentation.snr_db_max = 45
    cfg.augmentation.time_shift_ms = 5
    cfg.augmentation.gain_db_range = 1.5
    out = Path("artifacts/cross_validated")
    out.mkdir(parents=True, exist_ok=True)
    rep = Path("reports/cross_validated")
    rep.mkdir(parents=True, exist_ok=True)
    df = discover_dataset(cfg.paths.metadata_csv, cfg.paths.raw_dir)
    train, val, test = group_stratified_split(df, cfg.split)
    verify_no_group_leakage([train, val, test])
    dev = pd.concat([train, val], ignore_index=True)
    waves, _, clean, labels = _extract_split_arrays(dev, cfg)
    xs = [clean]
    ys = [labels]
    for k in range(4):
        rng = np.random.default_rng(100 + k)
        xs.append(
            np.stack(
                [
                    extract_log_mel(
                        augment_waveform(w, cfg.augmentation, rng=rng), cfg=cfg.features
                    )
                    for w in waves
                ]
            )[..., None]
        )
        ys.append(labels)
    x = np.concatenate(xs)
    y = np.concatenate(ys)
    fruit = dev.groupby("coconut_id", as_index=False).label.first()
    folds = list(
        StratifiedKFold(3, shuffle=True, random_state=42).split(fruit, fruit.label)
    )
    results = []
    members = []
    for fold, (ti, vi) in enumerate(folds):
        tids = set(fruit.iloc[ti].coconut_id)
        vids = set(fruit.iloc[vi].coconut_id)
        assert not tids & vids
        members.append(
            {"fold": fold, "train": sorted(tids), "validation": sorted(vids)}
        )
        mask = dev.coconut_id.isin(tids).to_numpy()
        vmask = dev.coconut_id.isin(vids).to_numpy()
        for head in ("gap", "frequency", "spectral"):
            tf.keras.backend.clear_session()
            print("CV", fold, head, flush=True)
            m, h = train_cnn(
                x[np.tile(mask, 5)],
                y[np.tile(mask, 5)],
                clean[vmask],
                labels[vmask],
                head=head,
                normalize_input=True,
                dropout_rate=0.3,
                learning_rate=0.0007,
                epochs=100,
                patience=18,
                seed=42,
            )
            p = m.predict(clean[vmask], verbose=0)
            score = compute_metrics(labels[vmask], p.argmax(1), cfg.class_names())
            best_epoch = (
                max(
                    range(len(h["loss"])),
                    key=lambda i: (h["val_macro_f1"][i], -h["val_loss"][i]),
                )
                + 1
            )
            results.append(
                {
                    "fold": fold,
                    "head": head,
                    "macro_f1": score["macro_f1"],
                    "accuracy": score["accuracy"],
                    "best_epoch": best_epoch,
                }
            )
            (rep / "cv_results.json").write_text(json.dumps(results, indent=2))
            print(results[-1], flush=True)
    (rep / "cv_groups.json").write_text(json.dumps(members, indent=2))
    averages = {
        head: float(np.mean([r["macro_f1"] for r in results if r["head"] == head]))
        for head in ("gap", "frequency", "spectral")
    }
    selected = max(averages, key=averages.get)
    epochs = int(np.median([r["best_epoch"] for r in results if r["head"] == selected]))
    print("Refit", selected, epochs, "CV means", averages, flush=True)
    tf.keras.backend.clear_session()
    tf.keras.utils.set_random_seed(42)
    m = build_small_cnn(
        head=selected,
        dropout_rate=0.3,
        learning_rate=0.0007,
        input_mean=float(x.mean()),
        input_std=float(x.std()),
    )
    m.fit(
        x,
        y,
        epochs=epochs,
        batch_size=32,
        class_weight=compute_balanced_class_weights(y, 3),
        verbose=0,
    )
    m.save(out / "cnn_model.keras")
    fp = export_tflite_float32(m, out / "model_float32.tflite")
    ip = export_tflite_int8(
        m, clean, out / "model_int8.tflite", num_rep_samples=len(clean)
    )
    _, _, xt, yt = _extract_split_arrays(test, cfg)
    pk = m.predict(xt, verbose=0)
    pf, _ = run_tflite_inference(fp, xt)
    pi, _ = run_tflite_inference(ip, xt)
    metrics = {
        name: compute_metrics(yt, p.argmax(1), cfg.class_names())
        for name, p in [("Keras", pk), ("TFLite float32", pf), ("TFLite int8", pi)]
    }
    old, _ = run_tflite_inference("artifacts/model_int8.tflite", xt)
    metrics["Reference int8"] = compute_metrics(yt, old.argmax(1), cfg.class_names())
    q = inspect_tflite_model(ip)
    q["comparison"] = compare_keras_and_tflite(pk, pi)
    q["accuracy_drop_percentage_points"] = 100 * (
        metrics["Keras"]["accuracy"] - metrics["TFLite int8"]["accuracy"]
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
    export_c_array(ip, out / "esp32/model_data.h", out / "esp32/model_data.cc")
    fruit_metrics = evaluate_fruit_level(
        test.coconut_id.to_numpy(), yt, pi, cfg.class_names()
    )
    summary = {
        "selected_head": selected,
        "refit_epochs": epochs,
        "cv_means": averages,
        "cv_results": results,
        "models": metrics,
        "fruit_level_int8": fruit_metrics,
        "quantization": q,
        "config": asdict(cfg),
        "environment": {"tensorflow": tf.__version__, "gpu": str(gpus)},
        "development_fruits": len(fruit),
        "test_fruits": test.coconut_id.nunique(),
    }
    (rep / "evaluation_summary.json").write_text(json.dumps(summary, indent=2))
    (out / "config.yaml").write_text(yaml.safe_dump(asdict(cfg), sort_keys=False))
    np.savez_compressed(
        out / "verification_vectors.npz",
        inputs=xt[:6],
        keras_probs=pk[:6],
        int8_probs=pi[:6],
    )
    plot_confusion_matrices(metrics, cfg.class_names(), rep / "confusion_matrices.png")
    lines = [
        "# Grouped cross-validation and refit",
        "",
        f"Selected `{selected}` by mean macro-F1 across 3 grouped development folds; refit {epochs} epochs on 109 fruits.",
        "",
        "| Model | Test accuracy | Test macro-F1 |",
        "|---|---:|---:|",
    ]
    for name, r in metrics.items():
        lines.append(f"| {name} | {r['accuracy']:.4f} | {r['macro_f1']:.4f} |")
    lines += [
        "",
        f"Int8: {q['file_kb']} KiB; drop {q['accuracy_drop_percentage_points']:.3f} percentage points.",
        f"Fruit aggregation: accuracy {fruit_metrics['accuracy']:.4f}, macro-F1 {fruit_metrics['macro_f1']:.4f}.",
        "",
        "The frozen test has only 18 fruits and one premature fruit. Results need independent device recordings.",
        "First single-validation search is retained in reports/improved; its high validation F1 did not generalize.",
        "CV and refit run on Windows RTX 3070 via WSL. No new independent labeled data added.",
    ]
    (rep / "evaluation_report.md").write_text("\n".join(lines) + "\n")
    assert not q["float_tensors"]
    assert q["file_kb"] < 100
    assert q["accuracy_drop_percentage_points"] <= 2
    print("FINAL", metrics, q, flush=True)


if __name__ == "__main__":
    main()
