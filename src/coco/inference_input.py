"""Select the declared model frontend; legacy models keep their original path."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import soundfile as sf

from coco.config import FeatureConfig, PipelineConfig
from coco.features import extract_log_mel
from coco.portable_frontend import features_from_pcm16
from coco.preprocessing import preprocess_file


def prepare_model_input(
    wav_path: str | Path, model_path: str | Path, cfg: PipelineConfig
) -> np.ndarray:
    """Return one model input, rejecting incompatible portable WAV/config/model files."""
    model_path = Path(model_path)
    manifest_path = model_path.parent / "model_manifest.json"
    if not manifest_path.exists():
        waveform = preprocess_file(wav_path, cfg=cfg.audio)
        feature = extract_log_mel(waveform, sr=cfg.audio.sample_rate, cfg=cfg.features)
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("frontend_id") != "portable-v1":
            raise ValueError("Unsupported model frontend in model_manifest.json")
        expected = manifest.get("models", {}).get(model_path.name)
        actual = hashlib.sha256(model_path.read_bytes()).hexdigest()
        if not expected or expected != actual:
            raise ValueError("Model is absent from manifest or its SHA-256 differs")
        if (cfg.audio.sample_rate != 16000 or
                asdict(cfg.features) != asdict(FeatureConfig()) or
                list(cfg.class_names()) != manifest.get("class_names")):
            raise ValueError("Config differs from the fixed portable-v1 feature/class contract")
        info = sf.info(wav_path)
        if info.samplerate != 16000 or info.channels != 1 or info.subtype != "PCM_16":
            raise ValueError("portable-v1 requires mono 16 kHz PCM16 WAV (no implicit resampling)")
        pcm, _ = sf.read(wav_path, dtype="int16")
        feature, _ = features_from_pcm16(pcm)
    return feature[np.newaxis, ..., np.newaxis].astype(np.float32)
