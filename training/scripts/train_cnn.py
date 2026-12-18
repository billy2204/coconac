"""Train a Spatial8k or DS8k baseline with one physical validation fruit per class."""

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.train_seven import load_observed


def split_by_fruit(groups, labels, seed):
    rng = np.random.default_rng(seed)
    classes, targets = np.unique(labels, return_inverse=True)
    if len(classes) < 2 or len(groups) != len(labels):
        raise ValueError("Expected labelled taps from at least two classes")
    held = []
    for cls in classes:
        fruits = np.unique(groups[labels == cls])
        if len(fruits) < 2:
            raise ValueError("Each class needs at least two distinct fruits")
        held.append(rng.choice(fruits))
    if any(len(np.unique(labels[groups == g])) != 1 for g in np.unique(groups)):
        raise ValueError("Conflicting labels on one fruit")
    val = np.isin(groups, held)
    return classes, targets, ~val, val


def train(source, out, kind, epochs, seed):
    import tensorflow as tf

    from scripts.networks import build_spatial_cnn, build_spatial_dscnn_s3

    rows, fs = load_observed(source)
    g = np.array([r["group"] for r in rows])
    y = np.array([r["label"] for r in rows])
    classes, targets, ix, vi = split_by_fruit(g, y, seed)
    tf.keras.utils.set_random_seed(seed)
    out.mkdir(parents=True, exist_ok=False)
    x = fs[..., None]
    mean = float(x[ix].mean())
    std = max(float(x[ix].std()), 1e-6)
    inp = tf.keras.Input(shape=(40, 20, 1))
    normalized = tf.keras.layers.Rescaling(1 / std, offset=-mean / std)(inp)
    builder = {"spatial": build_spatial_cnn, "ds": build_spatial_dscnn_s3}[kind]
    core = builder(num_classes=len(classes))
    model = tf.keras.Model(inp, core(normalized))
    model.compile(
        optimizer=tf.keras.optimizers.Adam(0.001),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    class_counts = np.bincount(targets[ix])
    weights = ix.sum() / (len(classes) * class_counts[targets[ix]])
    stop = tf.keras.callbacks.EarlyStopping(patience=15, restore_best_weights=True)
    result = model.fit(
        x[ix],
        targets[ix],
        sample_weight=weights,
        validation_data=(x[vi], targets[vi]),
        batch_size=32,
        epochs=epochs,
        callbacks=[stop],
        verbose=2,
    )
    model.save(out / "model.keras")
    report = dict(
        model=kind,
        seed=seed,
        class_ids=classes.tolist(),
        train_fruits=np.unique(g[ix]).tolist(),
        validation_fruits=np.unique(g[vi]).tolist(),
        history=result.history,
    )
    (out / "training.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "datasets/coconut27/source",
    )
    cli.add_argument("--model", choices=["spatial", "ds"], default="spatial")
    cli.add_argument("--epochs", type=int, default=80)
    cli.add_argument("--seed", type=int, default=42)
    args = cli.parse_args()
    if args.epochs < 1:
        cli.error("--epochs must be positive")
    train(args.source, args.out, args.model, args.epochs, args.seed)
