"""Evaluation metrics, per-microphone reporting, and visualization plots."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    class_names: tuple[str, ...],
) -> dict[str, Any]:
    """Compute accuracy, macro-F1, confusion matrix, and per-class report."""
    labels = list(range(len(class_names)))
    acc = float(accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_true, y_pred, labels=labels, average="weighted", zero_division=0))
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    report = classification_report(
        y_true,
        y_pred,
        labels=labels,
        target_names=list(class_names),
        output_dict=True,
        zero_division=0,
    )
    return {
        "n_samples": int(len(y_true)),
        "accuracy": acc,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "confusion_matrix": cm.tolist(),
        "classification_report": report,
    }


def evaluate_by_mic(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    mics: pd.Series | np.ndarray,
    class_names: tuple[str, ...],
) -> dict[str, dict[str, Any]]:
    """Compute evaluation metrics separately for each microphone type."""
    mic_arr = np.asarray(mics, dtype=str)
    results: dict[str, dict[str, Any]] = {}
    for mic_name in sorted(np.unique(mic_arr)):
        mask = mic_arr == mic_name
        results[str(mic_name)] = compute_metrics(
            y_true[mask],
            y_pred[mask],
            class_names=class_names,
        )
    return results


def evaluate_fruit_level(
    coconut_ids: pd.Series | np.ndarray,
    y_true: np.ndarray,
    probs: np.ndarray,
    class_names: tuple[str, ...],
) -> dict[str, Any]:
    """Aggregate tap-level probabilities by coconut_id (mean probability voting)."""
    df_tmp = pd.DataFrame({"coconut_id": np.asarray(coconut_ids, dtype=str), "y_true": y_true})
    for c in range(probs.shape[1]):
        df_tmp[f"p_{c}"] = probs[:, c]
    grouped = df_tmp.groupby("coconut_id", as_index=False).mean(numeric_only=True)
    y_fruit = grouped["y_true"].round().astype(int).to_numpy()
    p_cols = [f"p_{c}" for c in range(probs.shape[1])]
    y_pred_fruit = np.argmax(grouped[p_cols].to_numpy(), axis=1)
    return compute_metrics(y_fruit, y_pred_fruit, class_names=class_names)


def plot_class_balance(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    class_names: tuple[str, ...],
    out_path: str | Path,
) -> None:
    """Plot sample and fruit counts per class across splits."""
    rows = []
    for split_name, split_df in [("train", train_df), ("val", val_df), ("test", test_df)]:
        for idx, cname in enumerate(class_names):
            sub = split_df[split_df["label"] == idx]
            rows.append(
                {
                    "split": split_name,
                    "class": cname,
                    "samples": len(sub),
                    "fruits": sub["coconut_id"].nunique(),
                }
            )
    plot_df = pd.DataFrame(rows)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    sns.barplot(data=plot_df, x="class", y="fruits", hue="split", ax=axes[0])
    axes[0].set_title("Fruit Count per Class & Split")
    axes[0].set_ylabel("Coconuts")

    sns.barplot(data=plot_df, x="class", y="samples", hue="split", ax=axes[1])
    axes[1].set_title("Tap Sample Count per Class & Split")
    axes[1].set_ylabel("Tap samples")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_sample_spectrograms(
    waveforms: dict[int, np.ndarray],
    log_mels: dict[int, np.ndarray],
    class_names: tuple[str, ...],
    sr: int,
    out_path: str | Path,
) -> None:
    """Plot representative preprocessed waveform and 40x20 log-mel per class."""
    n = len(class_names)
    fig, axes = plt.subplots(2, n, figsize=(4.5 * n, 6))
    if n == 1:
        axes = np.array([[axes[0]], [axes[1]]])

    for col, cname in enumerate(class_names):
        w = waveforms.get(col)
        m = log_mels.get(col)
        if w is not None:
            t_ms = np.arange(len(w)) / sr * 1000.0
            axes[0, col].plot(t_ms, w, linewidth=0.8)
            axes[0, col].set_ylim(-1.05, 1.05)
            axes[0, col].set_xlabel("Time (ms)")
            axes[0, col].set_ylabel("Amplitude")
        axes[0, col].set_title(f"{cname} - Waveform (200 ms)")

        if m is not None:
            im = axes[1, col].imshow(m, origin="lower", aspect="auto", cmap="magma")
            axes[1, col].set_xlabel("Frame (10 ms hop)")
            axes[1, col].set_ylabel("Mel band (40)")
            fig.colorbar(im, ax=axes[1, col], fraction=0.046, pad=0.04)
        axes[1, col].set_title(f"{cname} - Log-Mel (40x20)")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_training_history(history: dict[str, list[float]], out_path: str | Path) -> None:
    """Plot CNN training/validation loss and validation macro-F1 curves."""
    epochs = np.arange(1, len(history.get("loss", [])) + 1)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))

    axes[0].plot(epochs, history.get("loss", []), label="train_loss")
    if "val_loss" in history:
        axes[0].plot(epochs, history["val_loss"], label="val_loss")
    axes[0].set_title("Cross-Entropy Loss")
    axes[0].set_xlabel("Epoch")
    axes[0].legend()

    if "val_macro_f1" in history:
        axes[1].plot(epochs, history["val_macro_f1"], label="val_macro_f1", color="tab:green")
    if "val_accuracy" in history:
        axes[1].plot(epochs, history["val_accuracy"], label="val_accuracy", linestyle="--")
    axes[1].set_title("Validation Macro-F1 & Accuracy")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylim(0.0, 1.05)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_confusion_matrices(
    models_metrics: dict[str, dict[str, Any]],
    class_names: tuple[str, ...],
    out_path: str | Path,
) -> None:
    """Plot confusion matrices side-by-side for all evaluated models."""
    names = list(models_metrics.keys())
    fig, axes = plt.subplots(1, len(names), figsize=(4.5 * len(names), 4))
    if len(names) == 1:
        axes = [axes]

    for ax, mname in zip(axes, names):
        cm = np.array(models_metrics[mname]["confusion_matrix"])
        acc = models_metrics[mname]["accuracy"]
        f1 = models_metrics[mname]["macro_f1"]
        sns.heatmap(
            cm,
            annot=True,
            fmt="d",
            cmap="Blues",
            xticklabels=class_names,
            yticklabels=class_names,
            cbar=False,
            ax=ax,
        )
        ax.set_title(f"{mname}\nAcc={acc:.3f}, Macro-F1={f1:.3f}")
        ax.set_xlabel("Predicted")
        ax.set_ylabel("True")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_model_comparison(
    models_metrics: dict[str, dict[str, Any]],
    out_path: str | Path,
) -> None:
    """Plot test accuracy and macro-F1 comparison across baselines, CNN, and TFLite."""
    rows = []
    for name, m in models_metrics.items():
        rows.append({"model": name, "metric": "Accuracy", "score": m["accuracy"]})
        rows.append({"model": name, "metric": "Macro-F1", "score": m["macro_f1"]})
    df = pd.DataFrame(rows)

    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    sns.barplot(data=df, x="model", y="score", hue="metric", ax=ax)
    ax.axhline(0.85, color="red", linestyle="--", linewidth=1, label="Target 0.85")
    ax.set_ylim(0.0, 1.05)
    ax.set_title("Test Set Performance Comparison")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
