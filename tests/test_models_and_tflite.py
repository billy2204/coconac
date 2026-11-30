"""End-to-end integration tests for baselines, Small 2D CNN, and TFLite int8 quantization."""

from __future__ import annotations

import numpy as np

from coco.config import PipelineConfig
from coco.data_sources import generate_synthetic_dataset
from coco.export_tflite import compare_keras_and_tflite
from coco.pipeline import run_pipeline


def test_full_pipeline_end_to_end_and_tflite_verification(tmp_path):
    raw_dir = tmp_path / "data" / "raw"
    processed_dir = tmp_path / "data" / "processed"
    meta_csv = tmp_path / "data" / "metadata.csv"
    artifacts_dir = tmp_path / "artifacts"
    reports_dir = tmp_path / "reports"

    generate_synthetic_dataset(
        raw_dir=raw_dir,
        metadata_csv=meta_csv,
        n_fruits_per_class=8,
        taps_per_fruit=5,
        sr=16000,
        seed=7,
        include_piezo=True,
    )

    cfg = PipelineConfig()
    cfg.paths.data_dir = str(tmp_path / "data")
    cfg.paths.raw_dir = str(raw_dir)
    cfg.paths.processed_dir = str(processed_dir)
    cfg.paths.metadata_csv = str(meta_csv)
    cfg.paths.artifacts_dir = str(artifacts_dir)
    cfg.paths.reports_dir = str(reports_dir)
    cfg.augmentation.copies_per_sample = 2
    cfg.training.epochs = 12
    cfg.training.early_stopping_patience = 6
    cfg.training.representative_samples = 60

    summary = run_pipeline(
        cfg=cfg,
        dataset_mode="local",
        save_processed=True,
    )

    assert (artifacts_dir / "cnn_model.keras").exists()
    assert (artifacts_dir / "model_float32.tflite").exists()
    assert (artifacts_dir / "model_int8.tflite").exists()
    assert (artifacts_dir / "esp32" / "model_data.h").exists()
    assert (artifacts_dir / "esp32" / "model_data.cc").exists()
    assert (reports_dir / "evaluation_summary.json").exists()
    assert (reports_dir / "evaluation_report.md").exists()
    assert any(processed_dir.glob("*.npy"))

    # Model size & quantization verification
    assert summary["quantization"]["tflite_int8_kb"] <= 100.0
    assert summary["checks"]["int8_size_under_100kb"] is True
    assert summary["quantization"]["fp32_vs_keras"]["prediction_agreement"] >= 0.99
    assert set(summary["per_mic_test"]["CNN TFLite (int8)"].keys()) == {"inmp441", "piezo"}

    # Direct comparison helper sanity check
    p1 = np.array([[0.8, 0.1, 0.1], [0.1, 0.7, 0.2]], dtype=np.float32)
    p2 = np.array([[0.78, 0.12, 0.1], [0.12, 0.68, 0.2]], dtype=np.float32)
    comp = compare_keras_and_tflite(p1, p2)
    assert comp["prediction_agreement"] == 1.0
    assert comp["prob_max_abs_diff"] < 0.05
