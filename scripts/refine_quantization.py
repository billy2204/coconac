"""Choose PTQ calibration by float/int8 fidelity on development data only."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf

from coco.augmentation import augment_waveform
from coco.config import PipelineConfig
from coco.datasets import discover_dataset, group_stratified_split
from coco.evaluation import compute_metrics, evaluate_fruit_level
from coco.export_tflite import (
    compare_keras_and_tflite,
    export_c_array,
    export_tflite_int8,
    inspect_tflite_model,
    run_tflite_inference,
)
from coco.features import extract_log_mel
from coco.pipeline import _extract_split_arrays


def main():
    tf.config.threading.set_intra_op_parallelism_threads(4)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    cfg = PipelineConfig.from_yaml("artifacts/cross_validated/config.yaml")
    out = Path("artifacts/cross_validated")
    rep = Path("reports/cross_validated")
    model = tf.keras.models.load_model(out / "cnn_model.keras")
    tr, va, te = group_stratified_split(
        discover_dataset(cfg.paths.metadata_csv, cfg.paths.raw_dir), cfg.split
    )
    dev = pd.concat([tr, va], ignore_index=True)
    waves, _, x, y = _extract_split_arrays(dev, cfg)
    rng = np.random.default_rng(112)
    aug = np.stack(
        [
            extract_log_mel(
                augment_waveform(w, cfg.augmentation, rng=rng), cfg=cfg.features
            )
            for w in waves
        ]
    )[..., None]
    fp = model.predict(x, verbose=0)
    byclass = [np.flatnonzero(y == c) for c in range(3)]
    balanced = np.concatenate([rng.choice(idx, 150, replace=True) for idx in byclass])
    candidates = {
        "clean": x,
        "clean_augmented": np.concatenate([x, aug]),
        "balanced": x[balanced],
    }
    scores = []
    for name, calibration in candidates.items():
        path = export_tflite_int8(
            model,
            calibration,
            out / f"calibration_{name}.tflite",
            num_rep_samples=len(calibration),
        )
        p, _ = run_tflite_inference(path, x)
        fidelity = compare_keras_and_tflite(fp, p)
        fidelity["balanced_agreement"] = float(
            np.mean([np.mean(fp[idx].argmax(1) == p[idx].argmax(1)) for idx in byclass])
        )
        scores.append(dict(name=name, **fidelity))
        print(scores[-1], flush=True)
    best = max(
        scores,
        key=lambda r: (
            r["balanced_agreement"],
            r["prediction_agreement"],
            -r["prob_mae"],
        ),
    )
    (rep / "calibration_search.json").write_text(
        json.dumps(
            {
                "selection": "Development prediction fidelity, class balanced agreement then total agreement then probability MAE. No test selection.",
                "candidates": scores,
                "selected": best,
            },
            indent=2,
        )
    )
    ip = out / "model_int8.tflite"
    ip.write_bytes((out / f"calibration_{best['name']}.tflite").read_bytes())
    _, _, xt, yt = _extract_split_arrays(te, cfg)
    pk = model.predict(xt, verbose=0)
    pi, _ = run_tflite_inference(ip, xt)
    summary = json.loads((rep / "evaluation_summary.json").read_text())
    summary["models"]["TFLite int8"] = compute_metrics(
        yt, pi.argmax(1), cfg.class_names()
    )
    summary["fruit_level_int8"] = evaluate_fruit_level(
        te.coconut_id.to_numpy(), yt, pi, cfg.class_names()
    )
    q = inspect_tflite_model(ip)
    q["comparison"] = compare_keras_and_tflite(pk, pi)
    q["accuracy_drop_percentage_points"] = 100 * (
        summary["models"]["Keras"]["accuracy"]
        - summary["models"]["TFLite int8"]["accuracy"]
    )
    q["macro_f1_drop"] = (
        summary["models"]["Keras"]["macro_f1"]
        - summary["models"]["TFLite int8"]["macro_f1"]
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
    q["calibration_selected"] = best
    summary["quantization"] = q
    (rep / "evaluation_summary.json").write_text(json.dumps(summary, indent=2))
    export_c_array(ip, out / "esp32/model_data.h", out / "esp32/model_data.cc")
    np.savez_compressed(
        out / "verification_vectors.npz",
        inputs=xt[:6],
        keras_probs=pk[:6],
        int8_probs=pi[:6],
    )
    print("FINAL", summary["models"]["TFLite int8"], q, flush=True)


if __name__ == "__main__":
    main()
