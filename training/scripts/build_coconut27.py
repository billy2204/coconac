"""Bootstrap 20 additional groups from seven observed coconuts, retaining lineage."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

import numpy as np


def digest(values):
    return hashlib.sha256(np.asarray(values, dtype="<f4").tobytes()).hexdigest()


def csv_bytes(rows):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode("utf-8")


def observed_rows(source):
    with np.load(source / "observed_logmel.npz", allow_pickle=False) as data:
        features, labels, groups = (data[k].copy() for k in ("logmel", "label", "group"))
    if features.shape != (140, 40, 20) or not np.isfinite(features).all():
        raise ValueError("Expected 140 finite 40 x 20 log-Mel matrices")
    if Counter(labels.tolist()) != {0: 80, 2: 60} or len(np.unique(groups)) != 7:
        raise ValueError("Expected four young and three old source coconuts")
    for group in np.unique(groups):
        mask = groups == group
        if mask.sum() != 20 or len(np.unique(labels[mask])) != 1:
            raise ValueError("Each source coconut must supply 20 taps of one class")
    observed = list(csv.DictReader(io.StringIO((source / "observed_taps.csv").read_text())))
    if len(observed) != 140:
        raise ValueError("Observed tap manifest has the wrong length")
    for i, row in enumerate(observed):
        if (
            int(row["source_index"]) != i
            or row["source_fruit_id"] != groups[i]
            or int(row["label"]) != labels[i]
            or row["feature_sha256"] != digest(features[i])
        ):
            raise ValueError(f"Observed manifest mismatch at {i}")
    return features, labels, groups, observed


def build(source, output, seed=20261218):
    features, labels, groups, observed = observed_rows(source)
    rng = np.random.default_rng(seed)
    choices = [(f"OBS-{i + 1:02}", group, False) for i, group in enumerate(np.unique(groups))]
    for label, name in ((0, "young"), (2, "old")):
        originals = np.unique(groups[labels == label])
        for i in range(10):
            choices.append((f"BOOT-{name}-{i + 1:02}", originals[i % len(originals)], True))
    slots, rows, indices = [], [], []
    for slot_id, group, synthetic in choices:
        available = np.flatnonzero(groups == group)
        selected = rng.choice(available, 20, replace=True) if synthetic else available
        label = int(labels[selected[0]])
        kind = "bootstrap_resample" if synthetic else "observed"
        slots.append(
            dict(
                group_id=slot_id,
                label=label,
                maturity="young" if label == 0 else "old",
                sample_kind=kind,
                is_synthetic=int(synthetic),
                source_fruit_id=str(group),
                tap_count=20,
            )
        )
        for tap, source_index in enumerate(selected, 1):
            i = int(source_index)
            rows.append(
                dict(
                    row_index=len(rows),
                    sample_id=f"{slot_id}-tap-{tap:02}",
                    group_id=slot_id,
                    tap=tap,
                    label=label,
                    maturity="young" if label == 0 else "old",
                    sample_kind=kind,
                    is_synthetic=int(synthetic),
                    source_index=i,
                    source_tap_id=observed[i]["source_tap_id"],
                    source_fruit_id=str(group),
                    split_group_id=str(group),
                    source_pcm_sha256=observed[i]["source_pcm_sha256"],
                    feature_sha256=digest(features[i]),
                )
            )
            indices.append(i)
    output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output / "features.npz",
        logmel=features[indices],
        label=labels[indices],
        group=groups[indices],
        source_index=np.array(indices, dtype=np.int64),
        sample_group=np.array([r["group_id"] for r in rows]),
        is_synthetic=np.array([r["is_synthetic"] for r in rows], dtype=bool),
    )
    (output / "groups.csv").write_bytes(csv_bytes(slots))
    (output / "taps.csv").write_bytes(csv_bytes(rows))
    info = dict(
        schema_version=1,
        seed=seed,
        method="Within-class bootstrap with replacement",
        independent_measured_coconuts=7,
        observed_taps=140,
        bootstrap_groups=20,
        bootstrap_rows=400,
        total_groups=27,
        total_rows=540,
        group_counts={"young": 14, "old": 13},
        row_counts={"young": 280, "old": 260},
        original_group_key="group",
        synthetic_display_group_key="sample_group",
        input_sha256={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(source.iterdir())
            if p.is_file()
        },
        validation="Use only observed rows for evaluation and split by source_fruit_id. "
        "Generate bootstrap rows from training coconuts after each split.",
        performance_metrics=None,
    )
    (output / "summary.json").write_text(json.dumps(info, indent=2) + "\n")
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    base = Path("runs") / "coconut27"
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "datasets/coconut27/source",
    )
    parser.add_argument("--output", type=Path, default=base)
    parser.add_argument("--seed", type=int, default=20261218)
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.output, args.seed), indent=2))
