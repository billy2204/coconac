"""Tests for audio preprocessing, onset cutting, filtering, and augmentation."""

from __future__ import annotations

import numpy as np

from coco.augmentation import add_noise_at_snr, augment_waveform, change_gain, time_shift
from coco.config import AudioConfig, AugmentationConfig
from coco.preprocessing import detect_onset, highpass_filter, preprocess_waveform


def test_preprocess_window_length_and_normalization():
    sr = 16000
    t = np.arange(int(0.5 * sr), dtype=np.float32) / sr
    onset_s = 0.15
    dt = np.maximum(0.0, t - onset_s)
    tap = (t >= onset_s).astype(np.float32) * np.sin(2 * np.pi * 400.0 * dt) * np.exp(-dt / 0.03)
    # Add strong 50 Hz mains hum to verify high-pass attenuation
    hum = 0.8 * np.sin(2 * np.pi * 50.0 * t)
    sig = tap + hum

    cfg = AudioConfig()
    out = preprocess_waveform(sig, sr=sr, cfg=cfg)
    assert out.shape == (3200,)
    assert out.dtype == np.float32
    assert np.max(np.abs(out)) <= 1.0 + 1e-6
    assert np.max(np.abs(out)) > 0.5


def test_highpass_attenuates_50hz_hum():
    sr = 16000
    t = np.arange(sr, dtype=np.float32) / sr
    hum = np.sin(2 * np.pi * 50.0 * t)
    tone_400 = np.sin(2 * np.pi * 400.0 * t)
    filtered_hum = highpass_filter(hum, sr=sr, cutoff_hz=80.0)
    filtered_tone = highpass_filter(tone_400, sr=sr, cutoff_hz=80.0)

    assert np.sqrt(np.mean(filtered_hum[1000:-1000] ** 2)) < 0.25
    assert np.sqrt(np.mean(filtered_tone[1000:-1000] ** 2)) > 0.65


def test_onset_detection_locates_tap_attack():
    sr = 16000
    sig = np.zeros(int(0.5 * sr), dtype=np.float32)
    onset_gt = int(0.18 * sr)
    t = np.arange(sig.size - onset_gt, dtype=np.float32) / sr
    sig[onset_gt:] = np.sin(2 * np.pi * 500.0 * t) * np.exp(-t / 0.025)

    est = detect_onset(sig, sr=sr, method="hybrid")
    assert abs(est - onset_gt) <= int(0.02 * sr)


def test_augmentation_shapes_and_snr():
    sr = 16000
    t = np.arange(3200, dtype=np.float32) / sr
    w = 0.5 * np.sin(2 * np.pi * 400.0 * t) * np.exp(-t / 0.03)
    rng = np.random.default_rng(123)

    shifted = time_shift(w, max_shift_ms=10.0, sr=sr, rng=rng)
    assert shifted.shape == w.shape

    noisy = add_noise_at_snr(w, noise=None, snr_db=25.0, rng=rng)
    noise_est = noisy - w
    sig_rms = np.sqrt(np.mean(w ** 2))
    noise_rms = np.sqrt(np.mean(noise_est ** 2))
    measured_snr = 20.0 * np.log10(sig_rms / noise_rms)
    assert 24.0 <= measured_snr <= 26.0

    gained = change_gain(w, gain_db=3.0)
    assert np.max(np.abs(gained)) <= 1.0

    aug = augment_waveform(w, cfg=AugmentationConfig(), sr=sr, rng=rng)
    assert aug.shape == (3200,)
    assert np.all(np.isfinite(aug))
