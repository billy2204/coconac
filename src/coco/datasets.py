"""Dataset loading, validation, and leakage-free fruit-level stratified splitting."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from coco.config import METADATA_COLUMNS, SplitConfig


def map_label_num_classes(label: int, num_classes: int) -> int:
    """Map 3-class label (0=premature, 1=mature, 2=overmature) to 3 or 2 classes."""
    if num_classes == 3:
        return int(label)
    if num_classes == 2:
        # 2-class fallback: premature/mature (0,1 -> 0) vs overmature (2 -> 1)
        return 0 if int(label) < 2 else 1
    raise ValueError(f"Unsupported num_classes={num_classes}; expected 2 or 3.")


def discover_dataset(
    metadata_csv: str | Path,
    raw_dir: str | Path,
    num_classes: int = 3,
) -> pd.DataFrame:
    """Load metadata.csv and resolve matching WAV files in data/raw/<coconut_id>/."""
    meta_path = Path(metadata_csv)
    raw_root = Path(raw_dir)
    if not meta_path.exists():
        raise FileNotFoundError(f"Metadata CSV not found: {meta_path}")

    df = pd.read_csv(meta_path)
    missing_cols = [c for c in METADATA_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"metadata.csv missing required columns: {missing_cols}")

    records: list[dict] = []
    has_filepath = "filepath" in df.columns
    has_tap_idx = "tap_idx" in df.columns

    for _, row in df.iterrows():
        coconut_id = str(row["coconut_id"])
        mic = str(row["mic"])
        mapped_label = map_label_num_classes(int(row["label"]), num_classes=num_classes)

        if has_filepath and pd.notna(row["filepath"]):
            wav_path = Path(str(row["filepath"]))
            if wav_path.exists():
                candidate_files = [wav_path]
            elif (raw_root.parent / wav_path).exists():
                candidate_files = [raw_root.parent / wav_path]
            elif (raw_root / wav_path).exists():
                candidate_files = [raw_root / wav_path]
            else:
                candidate_files = []
        elif has_tap_idx and pd.notna(row["tap_idx"]):
            tap_str = str(row["tap_idx"])
            p = raw_root / coconut_id / f"{tap_str}_{mic}.wav"
            if not p.exists():
                p = raw_root / coconut_id / f"{tap_str}.wav"
            candidate_files = [p] if p.exists() else []
        else:
            fruit_dir = raw_root / coconut_id
            if fruit_dir.exists():
                matched = sorted(fruit_dir.glob(f"*_{mic}.wav"))
                if not matched:
                    matched = sorted(fruit_dir.glob("*.wav"))
                candidate_files = matched
            else:
                candidate_files = []

        for wav in candidate_files:
            stem_parts = wav.stem.split("_", 1)
            tap_idx = stem_parts[0]
            rec = row.to_dict()
            rec["coconut_id"] = coconut_id
            rec["label"] = mapped_label
            rec["orig_label"] = int(row["label"])
            rec["mic"] = mic
            rec["tap_idx"] = str(row["tap_idx"]) if has_tap_idx and pd.notna(row["tap_idx"]) else tap_idx
            rec["filepath"] = str(wav)
            records.append(rec)

    if not records:
        raise RuntimeError(
            f"No WAV files matched metadata in {meta_path} under {raw_root}."
        )

    out = pd.DataFrame(records).drop_duplicates(subset=["filepath"]).reset_index(drop=True)
    return out


def group_stratified_split(
    df: pd.DataFrame,
    split_cfg: SplitConfig | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split samples strictly by coconut_id (fruit-level) with label stratification.

    Guarantees zero fruit overlap between train, val, and test splits, and ensures
    each class with >= 3 fruits receives at least 1 fruit in val and test.
    """
    cfg = split_cfg or SplitConfig()
    if abs((cfg.train_ratio + cfg.val_ratio + cfg.test_ratio) - 1.0) > 1e-5:
        raise ValueError("train_ratio + val_ratio + test_ratio must equal 1.0")

    fruit_df = (
        df.groupby("coconut_id", as_index=False)
        .agg({"label": "first"})
        .sort_values("coconut_id")
        .reset_index(drop=True)
    )

    rng = np.random.default_rng(cfg.seed)
    train_ids: list[str] = []
    val_ids: list[str] = []
    test_ids: list[str] = []

    for _, grp in fruit_df.groupby("label"):
        ids = grp["coconut_id"].to_numpy(dtype=str)
        rng.shuffle(ids)
        n = len(ids)

        if n == 1:
            train_ids.extend(ids.tolist())
        elif n == 2:
            train_ids.append(ids[0])
            test_ids.append(ids[1])
        else:
            n_val = max(1, int(round(n * cfg.val_ratio)))
            n_test = max(1, int(round(n * cfg.test_ratio)))
            while n_val + n_test >= n:
                if n_val >= n_test and n_val > 1:
                    n_val -= 1
                elif n_test > 1:
                    n_test -= 1
                else:
                    break
            n_train = n - n_val - n_test
            train_ids.extend(ids[:n_train].tolist())
            val_ids.extend(ids[n_train : n_train + n_val].tolist())
            test_ids.extend(ids[n_train + n_val :].tolist())

    train_set = set(train_ids)
    val_set = set(val_ids)
    test_set = set(test_ids)

    assert train_set.isdisjoint(val_set)
    assert train_set.isdisjoint(test_set)
    assert val_set.isdisjoint(test_set)

    train_df = df[df["coconut_id"].isin(train_set)].reset_index(drop=True)
    val_df = df[df["coconut_id"].isin(val_set)].reset_index(drop=True)
    test_df = df[df["coconut_id"].isin(test_set)].reset_index(drop=True)
    return train_df, val_df, test_df


def verify_no_group_leakage(splits: Iterable[pd.DataFrame]) -> None:
    """Raise AssertionError if any coconut_id appears in more than one split."""
    seen: set[str] = set()
    for part in splits:
        ids = set(part["coconut_id"].astype(str).tolist())
        overlap = seen & ids
        if overlap:
            raise AssertionError(f"Fruit leakage detected across splits: {sorted(overlap)[:5]}")
        seen |= ids
