"""Tests for MFCC-80, 40x20 log-mel extraction, and leakage-free fruit-level split."""

from __future__ import annotations

import numpy as np
import pandas as pd

from coco.config import FeatureConfig, SplitConfig
from coco.data_sources import _parse_header_id_and_label
from coco.datasets import discover_dataset, group_stratified_split, verify_no_group_leakage
from coco.features import extract_log_mel, extract_mfcc_features


def test_feature_dimensions():
    sr = 16000
    t = np.arange(3200, dtype=np.float32) / sr
    w = np.sin(2 * np.pi * 450.0 * t) * np.exp(-t / 0.04)
    cfg = FeatureConfig()

    mfcc_80 = extract_mfcc_features(w, sr=sr, cfg=cfg)
    assert mfcc_80.shape == (80,)
    assert np.all(np.isfinite(mfcc_80))

    log_mel = extract_log_mel(w, sr=sr, cfg=cfg)
    assert log_mel.shape == (40, 20)
    assert np.all(np.isfinite(log_mel))


def test_group_stratified_split_zero_fruit_leakage():
    rows = []
    # Include an imbalanced minority class (8 fruits) just like Caladcad et al.
    counts = {0: 8, 1: 20, 2: 32}
    fid = 1
    for lbl, n_fruits in counts.items():
        for _ in range(n_fruits):
            cid = f"F-{fid:03d}"
            fid += 1
            for tap in range(1, 5):
                rows.append(
                    {
                        "coconut_id": cid,
                        "label": lbl,
                        "mic": "inmp441" if tap <= 2 else "piezo",
                        "filepath": f"data/raw/{cid}/{tap}.wav",
                    }
                )
    df = pd.DataFrame(rows)

    train_df, val_df, test_df = group_stratified_split(
        df, SplitConfig(train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, seed=42)
    )
    verify_no_group_leakage([train_df, val_df, test_df])

    assert len(train_df) + len(val_df) + len(test_df) == len(df)
    # Every class with >= 3 fruits must appear in train, val, and test
    assert set(train_df["label"].unique()) == {0, 1, 2}
    assert set(val_df["label"].unique()) == {0, 1, 2}
    assert set(test_df["label"].unique()) == {0, 1, 2}


def test_caladcad_header_normalization_and_filepath_discovery(tmp_path, monkeypatch):
    import soundfile as sf

    assert _parse_header_id_and_label("c106_om") == ("CAL-106", 2)
    assert _parse_header_id_and_label("106_om") == ("CAL-106", 2)
    assert _parse_header_id_and_label("c1_im") == ("CAL-001", 0)
    assert _parse_header_id_and_label("c9_m") == ("CAL-009", 1)

    monkeypatch.chdir(tmp_path)
    wav_file = tmp_path / "data" / "raw" / "CAL-001" / "1_condenser.wav"
    wav_file.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(wav_file), np.zeros(1600, dtype=np.float32), 16000)

    meta = pd.DataFrame(
        [
            {
                "coconut_id": "CAL-001",
                "variety": "tall",
                "label": 0,
                "age_months": 7.0,
                "water_ml": 420,
                "meat_mm": 3.2,
                "mic": "condenser",
                "environment": "indoor",
                "date": "2023-04-01",
                "tap_idx": 1,
                "filepath": "data/raw/CAL-001/1_condenser.wav",
            }
        ]
    )
    meta_csv = tmp_path / "data" / "metadata.csv"
    meta.to_csv(meta_csv, index=False)

    discovered = discover_dataset(meta_csv, tmp_path / "data" / "raw", num_classes=3)
    assert len(discovered) == 1
    assert discovered.iloc[0]["coconut_id"] == "CAL-001"

