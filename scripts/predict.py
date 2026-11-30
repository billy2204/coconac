"""Run inference on a single coconut tap WAV file using Keras or TFLite int8 model."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from coco.config import PipelineConfig
from coco.export_tflite import run_tflite_inference
from coco.features import extract_log_mel
from coco.preprocessing import preprocess_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Predict coconut maturity from a WAV recording.")
    parser.add_argument("wav_path", type=str, help="Path to input WAV file.")
    parser.add_argument("--config", type=str, default="configs/default.yaml")
    parser.add_argument("--model", type=str, default="artifacts/model_int8.tflite")
    args = parser.parse_args()

    cfg = PipelineConfig.from_yaml(args.config)
    class_names = cfg.class_names()

    waveform = preprocess_file(args.wav_path, cfg=cfg.audio)
    log_mel = extract_log_mel(waveform, sr=cfg.audio.sample_rate, cfg=cfg.features)
    X = log_mel[np.newaxis, ..., np.newaxis].astype(np.float32)

    model_path = Path(args.model)
    if model_path.suffix == ".tflite":
        probs, latency_ms = run_tflite_inference(model_path, X)
        p = probs[0]
    else:
        import tensorflow as tf

        model = tf.keras.models.load_model(model_path)
        p = model.predict(X, verbose=0)[0]
        latency_ms = 0.0

    pred_idx = int(np.argmax(p))
    print(f"Predicted: {class_names[pred_idx]} (confidence={p[pred_idx]:.3f}, latency={latency_ms:.2f} ms)")
    for idx, cname in enumerate(class_names):
        print(f"  {cname}: {p[idx]:.4f}")


if __name__ == "__main__":
    main()
