"""End-to-end CoCo ML pipeline: data prep -> preprocessing -> baselines -> CNN -> TFLite int8."""

from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from coco.augmentation import apply_spec_augment, augment_waveform, load_noise_bank
from coco.config import PipelineConfig
from coco.data_sources import (
    download_caladcad_xlsx,
    download_esc50,
    generate_synthetic_dataset,
    parse_caladcad_xlsx_to_raw,
)
from coco.datasets import discover_dataset, group_stratified_split, verify_no_group_leakage
from coco.evaluation import (
    compute_metrics,
    evaluate_by_mic,
    evaluate_fruit_level,
    plot_class_balance,
    plot_confusion_matrices,
    plot_model_comparison,
    plot_sample_spectrograms,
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
from coco.features import extract_log_mel, extract_mfcc_features
from coco.models.baselines import train_random_forest, train_svm_rbf
from coco.models.cnn import train_cnn
from coco.preprocessing import extract_multi_tap_windows, preprocess_file


def _prepare_dataset(
    cfg: PipelineConfig,
    dataset_mode: str,
    do_download_caladcad: bool,
    do_download_esc50: bool,
) -> tuple[pd.DataFrame, str]:
    meta_csv = Path(cfg.paths.metadata_csv)
    raw_dir = Path(cfg.paths.raw_dir)
    caladcad_xlsx = Path(cfg.paths.external_dir) / "caladcad" / "coconut_acoustic_signals.xlsx"

    if do_download_esc50:
        print(f"[Data] Downloading ESC-50 background noise to {cfg.paths.esc50_dir}...")
        download_esc50(cfg.paths.esc50_dir)

    source_used = dataset_mode

    if dataset_mode == "caladcad" or do_download_caladcad:
        if not caladcad_xlsx.exists():
            print("[Data] Downloading Caladcad et al. dataset from Mendeley Data...")
            caladcad_xlsx = download_caladcad_xlsx(Path(cfg.paths.external_dir) / "caladcad")
        print(f"[Data] Parsing Caladcad workbook {caladcad_xlsx} -> {raw_dir}...")
        parse_caladcad_xlsx_to_raw(
            xlsx_path=caladcad_xlsx,
            raw_dir=raw_dir,
            metadata_csv=meta_csv,
            target_sr=cfg.audio.sample_rate,
        )
        source_used = "caladcad"
    elif dataset_mode == "synthetic":
        print(f"[Data] Generating 150-fruit synthetic coconut tapping dataset in {raw_dir}...")
        generate_synthetic_dataset(
            raw_dir=raw_dir,
            metadata_csv=meta_csv,
            n_fruits_per_class=50,
            taps_per_fruit=10,
            sr=cfg.audio.sample_rate,
            seed=cfg.split.seed,
        )
        source_used = "synthetic"
    elif dataset_mode == "auto":
        if meta_csv.exists() and any(raw_dir.rglob("*.wav")):
            source_used = "existing"
        elif caladcad_xlsx.exists() and caladcad_xlsx.stat().st_size > 100_000_000:
            print(f"[Data] Found local Caladcad workbook {caladcad_xlsx}; parsing to {raw_dir}...")
            parse_caladcad_xlsx_to_raw(
                xlsx_path=caladcad_xlsx,
                raw_dir=raw_dir,
                metadata_csv=meta_csv,
                target_sr=cfg.audio.sample_rate,
            )
            source_used = "caladcad"
        else:
            print(f"[Data] No local dataset found; generating 150-fruit synthetic dataset in {raw_dir}...")
            generate_synthetic_dataset(
                raw_dir=raw_dir,
                metadata_csv=meta_csv,
                n_fruits_per_class=50,
                taps_per_fruit=10,
                sr=cfg.audio.sample_rate,
                seed=cfg.split.seed,
            )
            source_used = "synthetic"
    elif dataset_mode == "local":
        source_used = "local"
    else:
        raise ValueError(f"Unknown dataset_mode: {dataset_mode}")

    df = discover_dataset(
        metadata_csv=meta_csv,
        raw_dir=raw_dir,
        num_classes=cfg.training.num_classes,
    )
    return df, source_used


def _extract_split_arrays(
    df: pd.DataFrame,
    cfg: PipelineConfig,
    save_processed_dir: Path | None = None,
    multi_tap: bool = True,
) -> tuple[list[np.ndarray], np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    waveforms: list[np.ndarray] = []
    mfccs: list[np.ndarray] = []
    mels: list[np.ndarray] = []
    labels: list[int] = []
    mics: list[str] = []
    coconut_ids: list[str] = []

    if save_processed_dir is not None:
        save_processed_dir.mkdir(parents=True, exist_ok=True)

    for _, row in df.iterrows():
        wins = (
            extract_multi_tap_windows(row["filepath"], cfg=cfg.audio, max_taps=4, min_sep_ms=320.0)
            if multi_tap
            else [preprocess_file(row["filepath"], cfg=cfg.audio)]
        )
        for sub_idx, w in enumerate(wins, start=1):
            mfcc = extract_mfcc_features(w, sr=cfg.audio.sample_rate, cfg=cfg.features)
            mel = extract_log_mel(w, sr=cfg.audio.sample_rate, cfg=cfg.features)

            if save_processed_dir is not None:
                suffix = f"_t{sub_idx}" if len(wins) > 1 else ""
                npy_name = f"{row['coconut_id']}_{row['tap_idx']}_{row['mic']}{suffix}.npy"
                np.save(save_processed_dir / npy_name, mel)

            waveforms.append(w)
            mfccs.append(mfcc)
            mels.append(mel)
            labels.append(int(row["label"]))
            mics.append(str(row["mic"]))
            coconut_ids.append(str(row["coconut_id"]))

    X_mfcc = np.stack(mfccs, axis=0).astype(np.float32)
    X_mel = np.stack(mels, axis=0)[..., np.newaxis].astype(np.float32)
    y = np.asarray(labels, dtype=np.int64)
    return waveforms, X_mfcc, X_mel, y, np.asarray(mics, dtype=str), np.asarray(coconut_ids, dtype=str)


def run_pipeline(
    cfg: PipelineConfig,
    dataset_mode: str = "auto",
    do_download_caladcad: bool = False,
    do_download_esc50: bool = False,
    save_processed: bool = True,
) -> dict[str, Any]:
    """Execute the full CoCo pipeline through trained models, TFLite int8 export, and evaluation."""
    artifacts_dir = Path(cfg.paths.artifacts_dir)
    reports_dir = Path(cfg.paths.reports_dir)
    processed_dir = Path(cfg.paths.processed_dir) if save_processed else None
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    class_names = cfg.class_names()

    # 1. Dataset loading & group stratified split
    df, source_used = _prepare_dataset(
        cfg=cfg,
        dataset_mode=dataset_mode,
        do_download_caladcad=do_download_caladcad,
        do_download_esc50=do_download_esc50,
    )
    train_df, val_df, test_df = group_stratified_split(df, cfg.split)
    verify_no_group_leakage([train_df, val_df, test_df])

    print(
        f"[Split] source={source_used} | total={len(df)} samples ({df['coconut_id'].nunique()} fruits) | "
        f"train={len(train_df)} ({train_df['coconut_id'].nunique()} fruits), "
        f"val={len(val_df)} ({val_df['coconut_id'].nunique()} fruits), "
        f"test={len(test_df)} ({test_df['coconut_id'].nunique()} fruits)"
    )
    plot_class_balance(train_df, val_df, test_df, class_names, reports_dir / "class_balance.png")

    # 2. Preprocessing & feature extraction (multi-tap segmentation)
    print("[Features] Preprocessing audio (multi-tap) and extracting 80-dim MFCC + 40x20 log-mel...")
    train_waves, X_train_mfcc_clean, X_train_mel_clean, y_train_clean, _, _ = _extract_split_arrays(
        train_df, cfg, save_processed_dir=processed_dir, multi_tap=True
    )
    val_waves, X_val_mfcc, X_val_mel, y_val, _, _ = _extract_split_arrays(
        val_df, cfg, save_processed_dir=processed_dir, multi_tap=True
    )
    test_waves, X_test_mfcc, X_test_mel, y_test, test_mics, test_fruits = _extract_split_arrays(
        test_df, cfg, save_processed_dir=processed_dir, multi_tap=True
    )

    # Save representative waveform & spectrogram plot (one per class from train)
    rep_waves: dict[int, np.ndarray] = {}
    rep_mels: dict[int, np.ndarray] = {}
    for idx, lbl in enumerate(y_train_clean):
        lbl_int = int(lbl)
        if lbl_int not in rep_waves:
            rep_waves[lbl_int] = train_waves[idx]
            rep_mels[lbl_int] = X_train_mel_clean[idx, :, :, 0]
        if len(rep_waves) == len(class_names):
            break
    plot_sample_spectrograms(
        rep_waves,
        rep_mels,
        class_names=class_names,
        sr=cfg.audio.sample_rate,
        out_path=reports_dir / "sample_spectrograms.png",
    )

    # 3. Train-only capped class-balanced augmentation + SpecAugment
    if cfg.augmentation.enabled and cfg.augmentation.copies_per_sample > 0:
        noise_bank = load_noise_bank(cfg.paths.esc50_dir, sr=cfg.audio.sample_rate)
        rng = np.random.default_rng(cfg.training.seed)
        aug_mfccs = [X_train_mfcc_clean]
        aug_mels = [X_train_mel_clean]
        aug_labels = [y_train_clean]

        counts = pd.Series(y_train_clean).value_counts().to_dict()
        max_cnt = max(counts.values())
        base_copies = int(cfg.augmentation.copies_per_sample)
        max_copies = max(base_copies, 10)
        target_total = max_cnt * (1 + base_copies)

        print(
            f"[Augment] Applying class-balanced train-only augmentation (base={base_copies}x, cap={max_copies}x, "
            f"SpecAugment=True, ESC-50 clips={len(noise_bank)})..."
        )
        for cls_id, cnt in sorted(counts.items()):
            cls_indices = np.where(y_train_clean == cls_id)[0]
            raw_copies = int(round((target_total - cnt) / max(1, cnt)))
            n_copies = max(base_copies, min(max_copies, raw_copies))
            copy_mfccs = []
            copy_mels = []
            copy_y = []
            for idx in cls_indices:
                w = train_waves[int(idx)]
                for _ in range(n_copies):
                    w_aug = augment_waveform(
                        w,
                        cfg=cfg.augmentation,
                        sr=cfg.audio.sample_rate,
                        noise_bank=noise_bank,
                        rng=rng,
                    )
                    copy_mfccs.append(extract_mfcc_features(w_aug, sr=cfg.audio.sample_rate, cfg=cfg.features))
                    m_aug = extract_log_mel(w_aug, sr=cfg.audio.sample_rate, cfg=cfg.features)
                    if rng.random() < 0.55:
                        m_aug = apply_spec_augment(m_aug, rng=rng, max_f_mask=4, max_t_mask=2)
                    copy_mels.append(m_aug)
                    copy_y.append(int(cls_id))
            if copy_mfccs:
                aug_mfccs.append(np.stack(copy_mfccs, axis=0).astype(np.float32))
                aug_mels.append(np.stack(copy_mels, axis=0)[..., np.newaxis].astype(np.float32))
                aug_labels.append(np.asarray(copy_y, dtype=np.int64))

        X_train_mfcc = np.concatenate(aug_mfccs, axis=0)
        X_train_mel = np.concatenate(aug_mels, axis=0)
        y_train = np.concatenate(aug_labels, axis=0)
        perm = rng.permutation(len(y_train))
        X_train_mfcc = X_train_mfcc[perm]
        X_train_mel = X_train_mel[perm]
        y_train = y_train[perm]
    else:
        X_train_mfcc = X_train_mfcc_clean
        X_train_mel = X_train_mel_clean
        y_train = y_train_clean

    # 4. Baseline models on 80-dim MFCC
    print("[Models] Training Random Forest (200 trees) and SVM (RBF) baselines...")
    rf_model = train_random_forest(
        X_train_mfcc,
        y_train,
        n_estimators=cfg.training.rf_n_estimators,
        seed=cfg.training.seed,
    )
    svm_model = train_svm_rbf(
        X_train_mfcc,
        y_train,
        c=cfg.training.svm_c,
        gamma=cfg.training.svm_gamma,
        seed=cfg.training.seed,
    )

    with open(artifacts_dir / "rf_mfcc.pkl", "wb") as f:
        pickle.dump(rf_model, f)
    with open(artifacts_dir / "svm_mfcc.pkl", "wb") as f:
        pickle.dump(svm_model, f)

    rf_probs = rf_model.predict_proba(X_test_mfcc)
    rf_preds = np.argmax(rf_probs, axis=1)
    svm_probs = svm_model.predict_proba(X_test_mfcc)
    svm_preds = np.argmax(svm_probs, axis=1)

    # 5. Spatial 2D CNN on 40x20 log-mel
    print("[Models] Training Spatial 2D CNN (16-24-32, Reshape, Dense-32) with val macro-F1 early stopping...")
    cnn_model, history = train_cnn(
        X_train=X_train_mel,
        y_train=y_train,
        X_val=X_val_mel,
        y_val=y_val,
        num_classes=cfg.training.num_classes,
        channels=cfg.training.cnn_channels,
        dropout_rate=cfg.training.dropout_rate,
        learning_rate=cfg.training.learning_rate,
        batch_size=cfg.training.batch_size,
        epochs=cfg.training.epochs,
        patience=cfg.training.early_stopping_patience,
        seed=cfg.training.seed,
    )
    keras_path = artifacts_dir / "cnn_model.keras"
    cnn_model.save(keras_path)
    plot_training_history(history, reports_dir / "training_history.png")

    cnn_probs = cnn_model.predict(X_test_mel, verbose=0)
    cnn_preds = np.argmax(cnn_probs, axis=1)

    # 6. TFLite export & int8 quantization verification
    print("[Quantization] Exporting TFLite float32 & full-integer int8 (200 rep samples)...")
    tflite_fp32_path = export_tflite_float32(cnn_model, artifacts_dir / "model_float32.tflite")
    tflite_int8_path = export_tflite_int8(
        cnn_model,
        X_rep=X_train_mel,
        out_path=artifacts_dir / "model_int8.tflite",
        num_rep_samples=cfg.training.representative_samples,
        seed=cfg.training.seed,
    )

    fp32_probs, fp32_ms = run_tflite_inference(tflite_fp32_path, X_test_mel)
    fp32_preds = np.argmax(fp32_probs, axis=1)

    int8_probs, int8_ms = run_tflite_inference(tflite_int8_path, X_test_mel)
    int8_preds = np.argmax(int8_probs, axis=1)
    int8_inspect = inspect_tflite_model(tflite_int8_path)

    c_array_info = export_c_array(
        tflite_int8_path,
        header_path=artifacts_dir / "esp32" / "model_data.h",
        source_path=artifacts_dir / "esp32" / "model_data.cc",
    )

    # 7. Comprehensive metrics & checks

    rf_metrics = compute_metrics(y_test, rf_preds, class_names)
    svm_metrics = compute_metrics(y_test, svm_preds, class_names)
    cnn_metrics = compute_metrics(y_test, cnn_preds, class_names)
    fp32_metrics = compute_metrics(y_test, fp32_preds, class_names)
    int8_metrics = compute_metrics(y_test, int8_preds, class_names)

    cnn_fruit_metrics = evaluate_fruit_level(test_fruits, y_test, cnn_probs, class_names)
    int8_fruit_metrics = evaluate_fruit_level(test_fruits, y_test, int8_probs, class_names)

    per_mic_metrics = {
        "RF (MFCC-80)": evaluate_by_mic(y_test, rf_preds, test_mics, class_names),
        "SVM-RBF (MFCC-80)": evaluate_by_mic(y_test, svm_preds, test_mics, class_names),
        "CNN Keras (fp32)": evaluate_by_mic(y_test, cnn_preds, test_mics, class_names),
        "CNN TFLite (int8)": evaluate_by_mic(y_test, int8_preds, test_mics, class_names),
    }

    fp32_vs_keras = compare_keras_and_tflite(cnn_probs, fp32_probs)
    int8_vs_keras = compare_keras_and_tflite(cnn_probs, int8_probs)

    int8_size_kb = tflite_int8_path.stat().st_size / 1024.0
    fp32_size_kb = tflite_fp32_path.stat().st_size / 1024.0
    quant_acc_drop_pct = (cnn_metrics["accuracy"] - int8_metrics["accuracy"]) * 100.0

    summary_models = {
        "RF (MFCC-80)": rf_metrics,
        "SVM-RBF (MFCC-80)": svm_metrics,
        "CNN Keras": cnn_metrics,
        "TFLite fp32": fp32_metrics,
        "TFLite int8": int8_metrics,
    }
    plot_confusion_matrices(summary_models, class_names, reports_dir / "confusion_matrices.png")
    plot_model_comparison(summary_models, reports_dir / "model_comparison.png")

    target_f1 = 0.85 if cfg.training.num_classes == 3 else 0.90
    checks = {
        "int8_size_under_100kb": bool(int8_size_kb <= cfg.training.max_tflite_kb),
        "quantization_drop_under_2pct": bool(quant_acc_drop_pct <= cfg.training.max_quant_drop_pct),
        "cnn_meets_target_macro_f1": bool(cnn_metrics["macro_f1"] >= target_f1),
        "int8_meets_target_macro_f1": bool(int8_metrics["macro_f1"] >= target_f1),
    }

    summary: dict[str, Any] = {
        "dataset_source": source_used,
        "num_classes": cfg.training.num_classes,
        "class_names": list(class_names),
        "splits": {
            "train_samples": int(len(train_df)),
            "train_augmented_samples": int(len(y_train)),
            "train_fruits": int(train_df["coconut_id"].nunique()),
            "val_samples": int(len(val_df)),
            "val_fruits": int(val_df["coconut_id"].nunique()),
            "test_samples": int(len(test_df)),
            "test_fruits": int(test_df["coconut_id"].nunique()),
        },
        "models": summary_models,
        "fruit_level_test": {
            "CNN Keras": cnn_fruit_metrics,
            "TFLite int8": int8_fruit_metrics,
        },
        "per_mic_test": per_mic_metrics,
        "quantization": {
            "keras_params": int(cnn_model.count_params()),
            "tflite_fp32_kb": round(fp32_size_kb, 2),
            "tflite_int8_kb": round(int8_size_kb, 2),
            "int8_activation_upper_bound_kb": int8_inspect["activation_upper_bound_kb"],
            "int8_largest_activation_kb": int8_inspect["largest_activation_kb"],
            "c_array_bytes": c_array_info["bytes"],
            "fp32_latency_ms": round(fp32_ms, 4),
            "int8_latency_ms": round(int8_ms, 4),
            "quant_accuracy_drop_pct": round(quant_acc_drop_pct, 3),
            "fp32_vs_keras": fp32_vs_keras,
            "int8_vs_keras": int8_vs_keras,
        },
        "checks": checks,
    }

    (reports_dir / "evaluation_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    _write_markdown_report(summary, reports_dir / "evaluation_report.md")
    return summary


def _write_markdown_report(summary: dict[str, Any], out_path: Path) -> None:
    lines = [
        "# CoCo Model Pipeline Evaluation Report",
        "",
        f"- **Dataset source**: `{summary['dataset_source']}`",
        f"- **Classes ({summary['num_classes']})**: `{', '.join(summary['class_names'])}`",
        (
            f"- **Splits (fruit-grouped)**: train={summary['splits']['train_samples']} "
            f"(aug={summary['splits']['train_augmented_samples']}, {summary['splits']['train_fruits']} fruits), "
            f"val={summary['splits']['val_samples']} ({summary['splits']['val_fruits']} fruits), "
            f"test={summary['splits']['test_samples']} ({summary['splits']['test_fruits']} fruits)"
        ),
        "",
        "## Test Set Performance",
        "",
        "| Model | Accuracy | Macro-F1 | Weighted-F1 |",
        "| :--- | :---: | :---: | :---: |",
    ]
    for name, m in summary["models"].items():
        lines.append(
            f"| {name} | {m['accuracy']:.4f} | {m['macro_f1']:.4f} | {m['weighted_f1']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Fruit-Level Majority/Probability Aggregation (Test)",
            "",
            "| Model | Fruits | Accuracy | Macro-F1 |",
            "| :--- | :---: | :---: | :---: |",
        ]
    )
    for name, m in summary["fruit_level_test"].items():
        lines.append(
            f"| {name} | {m['n_samples']} | {m['accuracy']:.4f} | {m['macro_f1']:.4f} |"
        )

    lines.extend(["", "## Per-Microphone Breakdown (Test)", ""])
    for model_name, mic_dict in summary["per_mic_test"].items():
        lines.append(f"### {model_name}")
        lines.append("| Mic | Samples | Accuracy | Macro-F1 |")
        lines.append("| :--- | :---: | :---: | :---: |")
        for mic_name, mm in mic_dict.items():
            lines.append(
                f"| {mic_name} | {mm['n_samples']} | {mm['accuracy']:.4f} | {mm['macro_f1']:.4f} |"
            )
        lines.append("")

    q = summary["quantization"]
    c = summary["checks"]
    lines.extend(
        [
            "## Quantization & Deployment Readiness",
            "",
            f"- **CNN parameter count**: {q['keras_params']}",
            f"- **TFLite float32 size**: {q['tflite_fp32_kb']:.2f} KB ({q['fp32_latency_ms']:.3f} ms/sample host CPU)",
            f"- **TFLite int8 size**: {q['tflite_int8_kb']:.2f} KB ({q['int8_latency_ms']:.3f} ms/sample host CPU)",
            f"- **TFLite int8 activation RAM upper bound**: {q['int8_activation_upper_bound_kb']:.2f} KB (largest tensor: {q['int8_largest_activation_kb']:.2f} KB)",
            f"- **Quantization accuracy drop (Keras -> int8)**: {q['quant_accuracy_drop_pct']:.3f}%",
            f"- **Keras vs int8 prediction agreement**: {q['int8_vs_keras']['prediction_agreement']:.4f}",
            f"- **Size <= 100 KB**: `{c['int8_size_under_100kb']}`",
            f"- **Quantization drop <= 2%**: `{c['quantization_drop_under_2pct']}`",
            f"- **CNN int8 meets target macro-F1**: `{c['int8_meets_target_macro_f1']}`",
        ]
    )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full CoCo coconut maturity ML pipeline.")
    parser.add_argument("--config", type=str, default="configs/default.yaml", help="Path to YAML config.")
    parser.add_argument(
        "--dataset-mode",
        type=str,
        default="auto",
        choices=["auto", "caladcad", "synthetic", "local"],
        help="Dataset selection mode.",
    )
    parser.add_argument("--num-classes", type=int, choices=[2, 3], default=None, help="Override class count (2 or 3).")
    parser.add_argument("--epochs", type=int, default=None, help="Override CNN training epochs.")
    parser.add_argument("--no-augment", action="store_true", help="Disable training waveform augmentation.")
    parser.add_argument("--download-caladcad", action="store_true", help="Download Caladcad et al. dataset.")
    parser.add_argument("--download-esc50", action="store_true", help="Download ESC-50 noise dataset.")
    parser.add_argument("--no-save-processed", action="store_true", help="Skip writing 40x20 .npy files.")
    parser.add_argument("--artifacts-dir", type=str, default=None, help="Override artifacts output directory.")
    parser.add_argument("--reports-dir", type=str, default=None, help="Override reports output directory.")
    args = parser.parse_args()

    cfg = PipelineConfig.from_yaml(args.config)
    if args.num_classes is not None:
        cfg.training.num_classes = args.num_classes
    if args.epochs is not None:
        cfg.training.epochs = args.epochs
    if args.no_augment:
        cfg.augmentation.enabled = False
    if args.artifacts_dir is not None:
        cfg.paths.artifacts_dir = args.artifacts_dir
    if args.reports_dir is not None:
        cfg.paths.reports_dir = args.reports_dir

    summary = run_pipeline(
        cfg=cfg,
        dataset_mode=args.dataset_mode,
        do_download_caladcad=args.download_caladcad,
        do_download_esc50=args.download_esc50,
        save_processed=not args.no_save_processed,
    )
    print("\n=== SUMMARY ===")
    for name, m in summary["models"].items():
        print(f"  {name:20s} | acc={m['accuracy']:.4f} | macro_f1={m['macro_f1']:.4f}")
    q = summary["quantization"]
    print(f"  TFLite int8 size: {q['tflite_int8_kb']:.2f} KB | Quant drop: {q['quant_accuracy_drop_pct']:.3f}%")
    print(f"  Checks: {summary['checks']}")


if __name__ == "__main__":
    main()
