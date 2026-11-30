"""Configuration loading and validation for the CoCo ML pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


CLASS_NAMES_3 = ("premature", "mature", "overmature")
CLASS_NAMES_2 = ("immature_or_mature", "overmature")

METADATA_COLUMNS = (
    "coconut_id",
    "variety",
    "label",
    "age_months",
    "water_ml",
    "meat_mm",
    "mic",
    "environment",
    "date",
)


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    pre_onset_ms: float = 10.0
    post_onset_ms: float = 190.0
    window_ms: float = 200.0
    highpass_hz: float = 80.0
    highpass_order: int = 4
    onset_method: str = "hybrid"  # "energy", "librosa", or "hybrid"
    energy_threshold_ratio: float = 0.15

    @property
    def window_samples(self) -> int:
        return int(round(self.sample_rate * self.window_ms / 1000.0))

    @property
    def pre_onset_samples(self) -> int:
        return int(round(self.sample_rate * self.pre_onset_ms / 1000.0))

    @property
    def post_onset_samples(self) -> int:
        return int(round(self.sample_rate * self.post_onset_ms / 1000.0))


@dataclass
class AugmentationConfig:
    enabled: bool = True
    copies_per_sample: int = 4
    time_shift_ms: float = 10.0
    snr_db_min: float = 20.0
    snr_db_max: float = 30.0
    gain_db_range: float = 3.0
    esc50_prob: float = 0.4


@dataclass
class FeatureConfig:
    n_mfcc: int = 20
    n_mels: int = 40
    n_fft: int = 512
    frame_ms: float = 25.0
    hop_ms: float = 10.0
    fmin: float = 80.0
    fmax: float | None = 8000.0
    target_frames: int = 20
    log_eps: float = 1e-6

    @property
    def win_length(self) -> int:
        return int(round(16000 * self.frame_ms / 1000.0))

    @property
    def hop_length(self) -> int:
        return int(round(16000 * self.hop_ms / 1000.0))


@dataclass
class SplitConfig:
    train_ratio: float = 0.70
    val_ratio: float = 0.15
    test_ratio: float = 0.15
    seed: int = 42


@dataclass
class TrainingConfig:
    num_classes: int = 3
    rf_n_estimators: int = 200
    svm_c: float = 1.0
    svm_gamma: str = "scale"
    cnn_channels: tuple[int, int, int] = (8, 16, 32)
    dropout_rate: float = 0.15
    learning_rate: float = 1e-3
    batch_size: int = 32
    epochs: int = 80
    early_stopping_patience: int = 15
    representative_samples: int = 200
    max_tflite_kb: float = 100.0
    max_quant_drop_pct: float = 2.0
    seed: int = 42


@dataclass
class PathsConfig:
    data_dir: str = "data"
    raw_dir: str = "data/raw"
    processed_dir: str = "data/processed"
    external_dir: str = "data/external"
    metadata_csv: str = "data/metadata.csv"
    esc50_dir: str = "data/external/esc50"
    artifacts_dir: str = "artifacts"
    reports_dir: str = "reports"


@dataclass
class PipelineConfig:
    audio: AudioConfig = field(default_factory=AudioConfig)
    augmentation: AugmentationConfig = field(default_factory=AugmentationConfig)
    features: FeatureConfig = field(default_factory=FeatureConfig)
    split: SplitConfig = field(default_factory=SplitConfig)
    training: TrainingConfig = field(default_factory=TrainingConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "PipelineConfig":
        with open(path, "r", encoding="utf-8") as f:
            raw: dict[str, Any] = yaml.safe_load(f) or {}

        cfg = cls()
        if "audio" in raw:
            cfg.audio = AudioConfig(**raw["audio"])
        if "augmentation" in raw:
            cfg.augmentation = AugmentationConfig(**raw["augmentation"])
        if "features" in raw:
            cfg.features = FeatureConfig(**raw["features"])
        if "split" in raw:
            cfg.split = SplitConfig(**raw["split"])
        if "training" in raw:
            t = dict(raw["training"])
            if "cnn_channels" in t:
                t["cnn_channels"] = tuple(t["cnn_channels"])
            cfg.training = TrainingConfig(**t)
        if "paths" in raw:
            cfg.paths = PathsConfig(**raw["paths"])
        return cfg

    def class_names(self) -> tuple[str, ...]:
        if self.training.num_classes == 2:
            return CLASS_NAMES_2
        return CLASS_NAMES_3
