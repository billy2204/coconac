"""Adapt pre-field FP32 models using exclusively seven fresh fruits, one vote per fruit."""

import argparse
import hashlib
import json
import os
import zlib
from pathlib import Path

import numpy as np


def validate_blocks(groups, y, blocks):
    if (
        len(groups) != 140
        or len(np.unique(groups)) != 7
        or (y == 0).sum() != 80
        or (y == 2).sum() != 60
    ):
        raise ValueError("Expected four young and three old coconuts, 20 taps each")
    for g in np.unique(groups):
        take = groups == g
        if len(np.unique(y[take])) != 1 or not np.array_equal(
            np.sort(blocks[take]), np.repeat(np.arange(1, 5), 5)
        ):
            raise ValueError(f"Incomplete or inconsistent group {g}")


def group_pairs(groups, y):
    for young in np.unique(groups[y == 0]):
        for old in np.unique(groups[y == 2]):
            test = np.isin(groups, [young, old])
            yield ~test, test


def load_observed(source):
    """Load only original taps and verify the ordering used by the five-tap replay."""
    from scripts.build_coconut27 import observed_rows

    fs, y, g, manifest = observed_rows(source)
    blocks = np.array([int(r["block"]) for r in manifest])
    validate_blocks(g, y, blocks)
    if (
        not np.array_equal(g, np.repeat(np.unique(g), 20))
        or not np.array_equal(blocks, np.tile(np.repeat(np.arange(1, 5), 5), 7))
        or [int(r["tap"]) for r in manifest] != list(range(1, 6)) * 28
    ):
        raise ValueError("Invalid fruit or block order")
    rows = [
        dict(
            group=str(g[i]),
            label=int(y[i]),
            block=int(blocks[i]),
            tap=int(r["tap"]),
            sha256=r["source_pcm_sha256"],
        )
        for i, r in enumerate(manifest)
    ]
    if len({r["sha256"] for r in rows}) != len(rows):
        raise ValueError("Duplicate ESP32 window")
    return rows, fs


def load(root):
    from scripts.features import logmel
    from scripts.paired_peaks import extract
    from scripts.prepare_field_dataset import cut

    rows, fs, traces = [], [], set()
    for i in range(1, 8):
        directory = root / f"{i:02d}"
        selection = directory / "selection.json"
        group = f"{root.name}-{i:02d}"
        label = "premature" if i <= 4 else "overmature"
        data = json.loads(selection.read_text())
        if data["fruit_id"] != group or data["label"] != label or len(data["selected"]) != 20:
            raise ValueError(f"Unexpected capture {directory}")
        cache = {}
        for index, event in enumerate(data["selected"]):
            source = event["source"]
            path = (directory / source).resolve()
            if not path.is_relative_to(directory.resolve()):
                raise ValueError("Wrong recording folder")
            if source not in cache:
                meta = json.loads((path / "fruit.json").read_text())
                if meta["fruit_id"] != group or meta["label"] != label:
                    raise ValueError("Mislabelled source")
                found, xf, _, _ = extract(path)
                cache[source] = ({item["onset"]: item for item in found}, xf)
            found, xf = cache[source]
            onset = event["onset"]
            if onset not in found:
                raise ValueError("Unmatched tap")
            x = cut(xf, onset)
            sha = hashlib.sha256(x.tobytes()).hexdigest()
            if sha in traces:
                raise ValueError("Duplicate ESP32 window")
            traces.add(sha)
            rows.append(
                dict(
                    group=group,
                    label=0 if i <= 4 else 2,
                    block=index // 5 + 1,
                    tap=index % 5 + 1,
                    source=source,
                    sha256=sha,
                    **found[onset],
                )
            )
            fs.append(logmel(x / np.max(abs(x))))
    validate_blocks(*[np.array([r[k] for r in rows]) for k in ("group", "label", "block")])
    return rows, np.array(fs)


def replay(exe, fs, probs, labels):
    import subprocess

    a = np.column_stack((fs.reshape(-1, 800), probs.reshape(-1, 6))).astype("f4")
    output = subprocess.check_output([exe], input=a.tobytes()).decode().splitlines()
    batch = np.array([int(row.split()[0]) for row in output])
    if len(batch) * 5 != len(labels) or not np.all(labels.reshape(-1, 5) == labels[::5, None]):
        raise ValueError("Mixed fruit in replay")
    expected = labels[::5]
    return dict(
        correct=int((batch == expected).sum()),
        more=int((batch == -1).sum()),
        wrong=int(((batch != expected) & (batch >= 0)).sum()),
        decisions=batch.tolist(),
    )


def evaluate(exe, features, pair, g, y):
    from scripts.retrain_field import metrics

    avg = pair.mean(1)
    return dict(
        **metrics(g, y, avg),
        batches=replay(exe, features, pair, y),
        by_fruit={
            str(name): dict(
                label=int(y[g == name][0]),
                correct_taps=int((avg[g == name].argmax(1) == y[g == name]).sum()),
                mean=avg[g == name].mean(0).round(5).tolist(),
                predicted=int(avg[g == name].mean(0).argmax()),
            )
            for name in np.unique(g)
        },
    )


def scratch(fs, y, train):
    """FP32 binary readout from scratch. Neither old weights nor old recordings."""
    from scipy.special import expit
    from sklearn.linear_model import LogisticRegression

    # Average log-mel power over four successive 50 ms intervals.
    x = fs.reshape(len(fs), 40, 4, 5).mean(3).reshape(len(fs), 160)
    center = x[train].mean(0)
    scale = x[train].std(0).clip(0.1)
    regularization = {"alpha": 10.0} if "alpha" in LogisticRegression().get_params() else {"C": 0.1}
    model = LogisticRegression(**regularization, class_weight="balanced", max_iter=1000)
    model.fit((x[train] - center) / scale, y[train])
    coef = (model.coef_[0] / scale).astype("f4")
    bias = np.float32(model.intercept_[0] - center @ coef)
    old = expit(x @ coef + bias)
    p = np.column_stack((1 - old, np.zeros_like(old), old))
    return p, np.r_[coef, bias]


def train(root, out, *, source=None, base_dir=None):
    import subprocess
    import tempfile

    from scripts.retrain_field import (
        balanced,
        digest,
        features,
        fit,
        metrics,
        original,
        patch,
        predict,
    )

    rows, fs = load(root) if root is not None else load_observed(source)
    out.mkdir(parents=True, exist_ok=False)
    g, y = [np.array([r[k] for r in rows]) for k in ("group", "label")]
    (out / "events.json").write_text(json.dumps(rows, indent=2, allow_nan=False) + "\n")
    np.savez_compressed(out / "new_esp.npz", logmel=fs, group=g, label=y)
    report = {"models": [], "sources": {}, "folds": []}
    for name in np.unique(g) if root is not None else []:
        samples = [r for r in rows if r["group"] == name]
        report["sources"][name] = dict(
            board_counted=sum(r["counted"] for r in samples),
            mac_clipped=sum(r["mac_clipped"] for r in samples),
            min_correlation=min(r["correlation"] for r in samples),
            peak_median=float(np.median([r["peak_hz"] for r in samples])),
        )
    splits = list(group_pairs(g, y))
    # Disjoint by fruit. Hold out one from each class, never any test tap in the loss.
    target = 0.92 * np.eye(3)[y] + 0.08 / 3

    def adapt(train_mask):
        weights = balanced(g[train_mask])
        for c in (0, 2):
            ix = y[train_mask] == c
            weights[ix] *= 0.5 * len(np.unique(g[train_mask])) / weights[ix].sum()
        return fit(x[train_mask], base, target[train_mask], weights)

    # Independent small binary baseline, trained from scratch on these 7 fruit only.
    scores = np.zeros((len(y), 3))
    counts = np.zeros((len(y), 1))
    for a, b in splits:
        scores[b] += scratch(fs, y, a)[0][b]
        counts[b] += 1
    scores /= counts
    full, params = scratch(fs, y, np.ones(len(y), bool))
    scratch_raw = params.astype("<f4").tobytes()
    (out / "scratch.fp32").write_bytes(scratch_raw)
    (out / "scratch.zlib").write_bytes(zlib.compress(scratch_raw, 9))
    report["scratch"] = {
        "size": len(scratch_raw),
        "sha256": digest(scratch_raw),
        "compressed": len(zlib.compress(scratch_raw, 9)),
        "held": metrics(g, y, scores),
        "refit": metrics(g, y, full),
    }
    predictions = []
    per_fold = [[] for _ in splits]
    for i in range(2):
        raw = original(i, base_dir)
        x, base, ref = features(raw, fs)
        held = np.zeros_like(ref, dtype=float)
        counts = np.zeros((len(g), 1))
        for n, (a, b) in enumerate(splits):
            pred = predict(x[b], adapt(a))
            per_fold[n].append(pred)
            held[b] += pred
            counts[b] += 1
        held /= counts
        final = adapt(np.ones(len(g), bool))
        for old, new in zip(base, final):
            raw = patch(raw, old[:-1].T, new[:-1].T)
            raw = patch(raw, old[-1], new[-1])
        blob = zlib.compress(raw, 9)
        if zlib.decompress(blob) != raw:
            raise RuntimeError("Lossless export failed")
        _, _, check = features(zlib.decompress(blob), fs)
        np.testing.assert_allclose(check, predict(x, final), atol=5e-6)
        (out / f"net{i}.tflite").write_bytes(raw)
        (out / f"net{i}.zlib").write_bytes(blob)
        report["models"].append(dict(sha256=digest(raw), raw=len(raw), compressed=len(blob)))
        predictions.append([ref, held, check])
    data = np.array(predictions).transpose(1, 2, 0, 3)
    np.savez(out / "predictions.npz", p=data, group=g, labels=y)
    with tempfile.TemporaryDirectory() as tmp:
        exe = str(Path(tmp) / "replay")
        base = Path(__file__).resolve().parents[1]
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O2",
                "-I",
                base.parent / "hardware/firmware/esp32s3_resume",
                base / "tests/firmware/replay_field.cpp",
                "-o",
                exe,
            ],
            check=True,
        )
        for key, probs in zip(["baseline", "out_of_fold_mean", "refit"], data, strict=True):
            report[key] = evaluate(exe, fs, probs, g, y)
        for (_, test), probs in zip(splits, per_fold, strict=True):
            report["folds"].append(
                evaluate(exe, fs[test], np.stack(probs, axis=1), g[test], y[test])
            )
    (out / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "folds"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--recordings", type=Path)
    inputs.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "datasets/coconut27/source",
    )
    parser.add_argument(
        "--base-dir",
        type=Path,
        help="Directory containing original assets.cpp and legacy_weights.h",
    )
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    train(args.recordings, args.out, source=args.source, base_dir=args.base_dir)
