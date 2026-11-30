"""Feature extraction: 80-dim MFCC+delta stats (baselines) and 40x20 log-mel (CNN)."""

from __future__ import annotations

import librosa
import numpy as np

from coco.config import FeatureConfig


def _fit_length(waveform: np.ndarray, target_len: int = 3200) -> np.ndarray:
    waveform = np.asarray(waveform, dtype=np.float32)
    if waveform.size == target_len:
        return waveform
    if waveform.size > target_len:
        return waveform[:target_len]
    out = np.zeros(target_len, dtype=np.float32)
    out[: waveform.size] = waveform
    return out


def extract_mfcc_features(
    waveform: np.ndarray,
    sr: int = 16000,
    cfg: FeatureConfig | None = None,
) -> np.ndarray:
    """Extract 20 MFCCs + 20 deltas, aggregated by mean and std -> 80-dim vector."""
    cfg = cfg or FeatureConfig()
    y = _fit_length(waveform, target_len=int(round(sr * 0.2)))
    win_length = int(round(sr * cfg.frame_ms / 1000.0))
    hop_length = int(round(sr * cfg.hop_ms / 1000.0))

    mfcc = librosa.feature.mfcc(
        y=y,
        sr=sr,
        n_mfcc=cfg.n_mfcc,
        n_fft=cfg.n_fft,
        win_length=win_length,
        hop_length=hop_length,
        fmin=cfg.fmin,
        fmax=cfg.fmax,
    )
    delta_width = min(9, mfcc.shape[1] if mfcc.shape[1] % 2 == 1 else max(3, mfcc.shape[1] - 1))
    delta = librosa.feature.delta(mfcc, width=delta_width)
    stacked = np.vstack([mfcc, delta])  # (40, T)

    mean = np.mean(stacked, axis=1)
    std = np.std(stacked, axis=1)
    return np.concatenate([mean, std], axis=0).astype(np.float32)


def extract_log_mel(
    waveform: np.ndarray,
    sr: int = 16000,
    cfg: FeatureConfig | None = None,
) -> np.ndarray:
    """Extract log-mel spectrogram with shape (40, 20) using 25 ms frames, 10 ms hop, 512 FFT."""
    cfg = cfg or FeatureConfig()
    y = _fit_length(waveform, target_len=int(round(sr * 0.2)))
    win_length = int(round(sr * cfg.frame_ms / 1000.0))
    hop_length = int(round(sr * cfg.hop_ms / 1000.0))

    mel = librosa.feature.melspectrogram(
        y=y,
        sr=sr,
        n_fft=cfg.n_fft,
        win_length=win_length,
        hop_length=hop_length,
        n_mels=cfg.n_mels,
        fmin=cfg.fmin,
        fmax=cfg.fmax,
        power=2.0,
        center=True,
    )
    log_mel = np.log(np.maximum(mel, 0.0) + cfg.log_eps).astype(np.float32)

    # Ensure exact (n_mels, target_frames) = (40, 20)
    frames = log_mel.shape[1]
    if frames >= cfg.target_frames:
        return log_mel[:, : cfg.target_frames]
    padded = np.full((cfg.n_mels, cfg.target_frames), np.log(cfg.log_eps), dtype=np.float32)
    padded[:, :frames] = log_mel
    return padded
