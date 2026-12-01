"""Refit the CV-selected architecture at three fixed seeds and export probability average."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf
import yaml

from coco.augmentation import augment_waveform
from coco.config import PipelineConfig
from coco.datasets import discover_dataset, group_stratified_split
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
from coco.models.cnn import build_small_cnn, compute_balanced_class_weights
from coco.pipeline import _extract_split_arrays


def main():
    gpus = tf.config.list_physical_devices("GPU")
    if not gpus:
        raise RuntimeError("CUDA GPU required")
    for gpu in gpus:
        tf.config.experimental.set_memory_growth(gpu, True)
    tf.config.threading.set_intra_op_parallelism_threads(4)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    selected = json.loads(
        Path("reports/cross_validated/evaluation_summary.json").read_text()
    )
    cfg = PipelineConfig.from_yaml("artifacts/cross_validated/config.yaml")
    out = Path("artifacts/ensemble")
    out.mkdir(parents=True, exist_ok=True)
    rep = Path("reports/ensemble")
    rep.mkdir(parents=True, exist_ok=True)
    tr, va, te = group_stratified_split(
        discover_dataset(cfg.paths.metadata_csv, cfg.paths.raw_dir), cfg.split
    )
    dev = pd.concat([tr, va], ignore_index=True)
    waves, _, xc, yc = _extract_split_arrays(dev, cfg)
    xs = [xc]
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
    x = np.concatenate(xs)
    y = np.tile(yc, 5)
    members = []
    for seed in [42, 17, 73]:
        tf.keras.utils.set_random_seed(seed)
        m = build_small_cnn(
            head=selected["selected_head"],
            dropout_rate=0.3,
            learning_rate=0.0007,
            input_mean=float(x.mean()),
            input_std=float(x.std()),
        )
        m.name = f"member_{seed}"
        if seed == 42:
            m = tf.keras.models.load_model("artifacts/cross_validated/cnn_model.keras")
            m.name = f"member_{seed}"
        else:
            m.fit(
                x,
                y,
                batch_size=32,
                epochs=selected["refit_epochs"],
                class_weight=compute_balanced_class_weights(y, 3),
                verbose=0,
            )
        members.append(m)
        print("Trained seed", seed, flush=True)
    inp = tf.keras.Input(shape=xc.shape[1:], name="log_mel_input")
    model = tf.keras.Model(
        inp,
        tf.keras.layers.Average()([m(inp, training=False) for m in members]),
        name="coco_frequency_ensemble",
    )
    model.save(out / "cnn_model.keras")
    fp = export_tflite_float32(model, out / "model_float32.tflite")
    ip = export_tflite_int8(
        model, xc, out / "model_int8.tflite", num_rep_samples=len(xc)
    )
    _, _, xt, yt = _extract_split_arrays(te, cfg)
    pk = model.predict(xt, verbose=0)
    pf, _ = run_tflite_inference(fp, xt)
    pi, _ = run_tflite_inference(ip, xt)
    po, _ = run_tflite_inference("artifacts/model_int8.tflite", xt)
    metrics = {
        name: compute_metrics(yt, p.argmax(1), cfg.class_names())
        for name, p in [
            ("Keras", pk),
            ("TFLite float32", pf),
            ("TFLite int8", pi),
            ("Reference int8", po),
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
    q["operators"] = sorted({op["op_name"] for op in it._get_ops_details()})
    q["input_dtype"] = str(it.get_input_details()[0]["dtype"])
    q["output_dtype"] = str(it.get_output_details()[0]["dtype"])
    fruit = evaluate_fruit_level(te.coconut_id.to_numpy(), yt, pi, cfg.class_names())
    gates = {
        "full_integer": not q["float_tensors"],
        "flash_under_100kib": q["file_kb"] <= 100,
        "accuracy_drop_under_2pp": q["accuracy_drop_percentage_points"] <= 2,
        "macro_f1_drop_under_002": q["macro_f1_drop"] <= 0.02,
        "improves_reference_macro_f1": metrics["TFLite int8"]["macro_f1"]
        > metrics["Reference int8"]["macro_f1"],
    }
    summary = {
        "models": metrics,
        "fruit_level_int8": fruit,
        "quantization": q,
        "gates": gates,
        "seeds": [42, 17, 73],
        "selected_head": selected["selected_head"],
        "refit_epochs": selected["refit_epochs"],
        "cv_means": selected["cv_means"],
        "config": selected["config"],
        "environment": selected["environment"],
        "limitations": [
            "Only 8 premature fruits, one in test.",
            "Test reused across exploratory iterations; external confirmation set is required.",
            "No new independent labeled fruit data; augmentation is train only.",
            "No ESP32 timing or tensor arena measured.",
        ],
    }
    (rep / "evaluation_summary.json").write_text(json.dumps(summary, indent=2))
    (out / "config.yaml").write_text(
        yaml.safe_dump(selected["config"], sort_keys=False)
    )
    np.savez_compressed(
        out / "verification_vectors.npz",
        inputs=xt[:6],
        keras_probs=pk[:6],
        int8_probs=pi[:6],
    )
    export_c_array(ip, out / "esp32/model_data.h", out / "esp32/model_data.cc")
    plot_confusion_matrices(metrics, cfg.class_names(), rep / "confusion_matrices.png")
    lines = [
        "# CoCo frequency ensemble",
        "",
        f"CV-selected `{selected['selected_head']}`; 3 fixed seeds, {selected['refit_epochs']} refit epochs on 109 development fruits.",
        "",
        "| Model | Accuracy | Macro-F1 |",
        "|---|---:|---:|",
    ]
    for name, r in metrics.items():
        lines.append(f"| {name} | {r['accuracy']:.4f} | {r['macro_f1']:.4f} |")
    lines += [
        "",
        f"Int8: {q['file_kb']:.2f} KiB; accuracy drop {q['accuracy_drop_percentage_points']:.3f} percentage points; macro-F1 drop {q['macro_f1_drop']:.4f}.",
        f"Fruit-level accuracy {fruit['accuracy']:.4f}, macro-F1 {fruit['macro_f1']:.4f}.",
        "",
        f"Acceptance checks: {gates}",
        "",
    ] + summary["limitations"]
    (rep / "evaluation_report.md").write_text("\n".join(lines) + "\n")
    print("FINAL", metrics, q, gates, flush=True)


if __name__ == "__main__":
    main()
