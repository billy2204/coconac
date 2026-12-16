"""Data augmentation utilities applied strictly to training waveforms."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from coco.config import AugmentationConfig
from coco.preprocessing import load_audio


def load_noise_bank(esc50_dir: str | Path, sr: int = 16000, max_clips: int = 120) -> list[np.ndarray]:
    """Load background noise WAV clips (e.g., ESC-50) if available on disk."""
    root = Path(esc50_dir)
    if not root.exists():
        return []

    wav_files = sorted(root.rglob("*.wav"))[:max_clips]
    clips: list[np.ndarray] = []
    for wav in wav_files:
        try:
            audio, _ = load_audio(wav, target_sr=sr)
            if audio.size >= int(0.2 * sr) and float(np.max(np.abs(audio))) > 1e-4:
                clips.append(audio)
        except Exception:
            continue
    return clips


def time_shift(
    waveform: np.ndarray,
    max_shift_ms: float = 10.0,
    sr: int = 16000,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Shift waveform in time by up to +-max_shift_ms with zero padding."""
    rng = rng or np.random.default_rng()
    max_samples = int(round(sr * max_shift_ms / 1000.0))
    if max_samples <= 0 or waveform.size == 0:
        return waveform.copy()

    shift = int(rng.integers(-max_samples, max_samples + 1))
    if shift == 0:
        return waveform.copy()

    out = np.zeros_like(waveform, dtype=np.float32)
    if shift > 0:
        out[shift:] = waveform[:-shift]
    else:
        out[:shift] = waveform[-shift:]
    return out


def add_noise_at_snr(
    waveform: np.ndarray,
    noise: np.ndarray | None,
    snr_db: float,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Mix white or external background noise into waveform at specified SNR (dB)."""
    rng = rng or np.random.default_rng()
    sig_rms = float(np.sqrt(np.mean(waveform ** 2)))
    if sig_rms <= 1e-8:
        return waveform.copy()

    if noise is None or noise.size == 0:
        noise_seg = rng.standard_normal(waveform.shape).astype(np.float32)
    else:
        if noise.size < waveform.size:
            reps = int(np.ceil(waveform.size / noise.size))
            noise_seg = np.tile(noise, reps)[: waveform.size]
        else:
            start = int(rng.integers(0, noise.size - waveform.size + 1))
            noise_seg = noise[start : start + waveform.size]

    noise_rms = float(np.sqrt(np.mean(noise_seg ** 2)))
    if noise_rms <= 1e-8:
        return waveform.copy()

    target_noise_rms = sig_rms / (10.0 ** (snr_db / 20.0))
    scaled_noise = noise_seg * (target_noise_rms / noise_rms)
    return (waveform + scaled_noise).astype(np.float32)


def change_gain(
    waveform: np.ndarray,
    gain_db: float,
) -> np.ndarray:
    """Scale waveform amplitude by gain_db and clip cleanly to [-1.0, 1.0]."""
    scale = 10.0 ** (gain_db / 20.0)
    return np.clip(waveform * scale, -1.0, 1.0).astype(np.float32)


def augment_waveform(
    waveform: np.ndarray,
    cfg: AugmentationConfig,
    sr: int = 16000,
    noise_bank: list[np.ndarray] | None = None,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Apply time shift (+-10 ms), noise (20-30 dB SNR), and gain change (+-3 dB)."""
    rng = rng or np.random.default_rng()
    out = time_shift(waveform, max_shift_ms=cfg.time_shift_ms, sr=sr, rng=rng)

    snr_db = float(rng.uniform(cfg.snr_db_min, cfg.snr_db_max))
    noise_clip = None
    if noise_bank and float(rng.random()) < cfg.esc50_prob:
        idx = int(rng.integers(0, len(noise_bank)))
        noise_clip = noise_bank[idx]
    out = add_noise_at_snr(out, noise=noise_clip, snr_db=snr_db, rng=rng)

    gain_db = float(rng.uniform(-cfg.gain_db_range, cfg.gain_db_range))
    out = change_gain(out, gain_db=gain_db)
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def apply_spec_augment(
    mel: np.ndarray,
    rng: np.random.Generator,
    max_f_mask: int = 4,
    max_t_mask: int = 2,
) -> np.ndarray:
    """Apply SpecAugment frequency and time masking to a 2D log-mel spectrogram."""
    out = mel.copy()
    fill_val = float(np.min(out))
    n_mels, n_frames = out.shape[:2]
    f_w = int(rng.integers(0, max_f_mask + 1))
    if f_w > 0:
        f0 = int(rng.integers(0, max(1, n_mels - f_w + 1)))
        out[f0 : f0 + f_w, :] = fill_val
    t_w = int(rng.integers(0, max_t_mask + 1))
    if t_w > 0:
        t0 = int(rng.integers(0, max(1, n_frames - t_w + 1)))
        out[:, t0 : t0 + t_w] = fill_val
    return out
