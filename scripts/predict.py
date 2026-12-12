"""Run inference on a single coconut tap WAV file using Keras or TFLite and its declared frontend."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from coco.config import PipelineConfig
from coco.export_tflite import run_tflite_inference
from coco.inference_input import prepare_model_input


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Predict coconut maturity from a WAV recording."
    )
    parser.add_argument("wav_path", type=str, help="Path to input WAV file.")
    parser.add_argument("--config", type=str, default=None)
    parser.add_argument(
        "--model", type=str, default="artifacts/ensemble/model_float32.tflite"
    )
    args = parser.parse_args()

    model_path = Path(args.model)
    config_path = (
        Path(args.config) if args.config else model_path.parent / "config.yaml"
    )
    if not config_path.exists():
        config_path = Path("configs/default.yaml")
    cfg = PipelineConfig.from_yaml(config_path)
    class_names = cfg.class_names()

    X = prepare_model_input(args.wav_path, model_path, cfg)

    model_path = Path(args.model)
    if model_path.suffix == ".tflite":
        probs, latency_ms = run_tflite_inference(model_path, X)
        p = probs[0]
    else:
        import tensorflow as tf

        model = tf.keras.models.load_model(model_path)
        p = model.predict(X, verbose=0)[0]
        latency_ms = 0.0

    if len(p) != len(class_names):
        raise ValueError(
            "Model class count differs from config; provide the matching --config."
        )
    pred_idx = int(np.argmax(p))
    print(
        f"Predicted: {class_names[pred_idx]} (confidence={p[pred_idx]:.3f}, latency={latency_ms:.2f} ms)"
    )
    for idx, cname in enumerate(class_names):
        print(f"  {cname}: {p[idx]:.4f}")


if __name__ == "__main__":
    main()
