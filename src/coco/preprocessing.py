"""Audio loading, filtering, onset detection, windowing, and normalization."""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import butter, find_peaks, sosfilt, sosfiltfilt

from coco.config import AudioConfig


def load_audio(path: str | Path, target_sr: int = 16000) -> tuple[np.ndarray, int]:
    """Load an audio file as mono float32 resampled to target_sr."""
    audio, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if audio.ndim == 2:
        audio = np.mean(audio, axis=1)
    audio = np.asarray(audio, dtype=np.float32)
    if sr != target_sr and audio.size > 0:
        audio = librosa.resample(audio, orig_sr=sr, target_sr=target_sr).astype(np.float32)
        sr = target_sr
    return audio, sr


def highpass_filter(
    signal: np.ndarray,
    sr: int = 16000,
    cutoff_hz: float = 80.0,
    order: int = 4,
) -> np.ndarray:
    """Apply a Butterworth high-pass filter to remove mains hum and wind rumble."""
    signal = np.asarray(signal, dtype=np.float32)
    if signal.size == 0 or cutoff_hz <= 0 or cutoff_hz >= sr * 0.5:
        return signal.copy()

    sos = butter(order, cutoff_hz / (0.5 * sr), btype="highpass", output="sos")
    # sosfiltfilt needs > 3 * (2 * num_sections + 1) samples (~27 for order 4)
    min_len = 3 * (2 * sos.shape[0] + 1) + 1
    if signal.size > min_len:
        filtered = sosfiltfilt(sos, signal)
    else:
        filtered = sosfilt(sos, signal)
    return np.asarray(filtered, dtype=np.float32)


def normalize_amplitude(signal: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    """Normalize waveform peak amplitude strictly into [-1.0, 1.0]."""
    signal = np.asarray(signal, dtype=np.float32)
    if signal.size == 0:
        return signal.copy()
    peak = float(np.max(np.abs(signal)))
    if peak <= eps:
        return np.zeros_like(signal, dtype=np.float32)
    return np.clip(signal / peak, -1.0, 1.0).astype(np.float32)


def _short_time_rms(signal: np.ndarray, frame_len: int, hop_len: int) -> np.ndarray:
    if signal.size < frame_len:
        return np.array([float(np.sqrt(np.mean(signal ** 2)))], dtype=np.float32)
    frames = librosa.util.frame(signal, frame_length=frame_len, hop_length=hop_len)
    return np.sqrt(np.mean(frames ** 2, axis=0) + 1e-12).astype(np.float32)


def detect_onset(
    signal: np.ndarray,
    sr: int = 16000,
    method: str = "hybrid",
    energy_threshold_ratio: float = 0.15,
) -> int:
    """Detect the tap onset sample index.

    Methods:
        - "energy": short-time RMS energy attack detection around dominant tap peak.
        - "librosa": librosa.onset.onset_detect with backtracking.
        - "hybrid": tries energy-refined dominant tap attack, falling back to librosa onset.
    """
    signal = np.asarray(signal, dtype=np.float32)
    if signal.size == 0:
        return 0

    frame_len = max(16, int(round(0.005 * sr)))  # 5 ms
    hop_len = max(8, int(round(0.001 * sr)))     # 1 ms

    if method == "librosa":
        onsets = librosa.onset.onset_detect(
            y=signal,
            sr=sr,
            hop_length=max(64, int(round(0.004 * sr))),
            backtrack=True,
            units="samples",
        )
        if len(onsets) > 0:
            return int(onsets[0])

    rms = _short_time_rms(signal, frame_len=frame_len, hop_len=hop_len)
    peak_frame = int(np.argmax(rms))
    peak_val = float(rms[peak_frame])
    if peak_val <= 1e-8:
        return 0

    thresh = max(1e-7, peak_val * energy_threshold_ratio)

    # Search for first prominent tap peak (>= 40% of global max RMS) in case of multiple taps
    prominent = np.where(rms >= 0.40 * peak_val)[0]
    target_peak = int(prominent[0]) if len(prominent) > 0 else peak_frame

    # Walk backward from target_peak to find leading attack edge
    onset_frame = target_peak
    while onset_frame > 0 and rms[onset_frame - 1] >= thresh:
        onset_frame -= 1

    onset_sample = onset_frame * hop_len

    if method == "hybrid":
        try:
            onsets = librosa.onset.onset_detect(
                y=signal,
                sr=sr,
                hop_length=max(64, int(round(0.004 * sr))),
                backtrack=True,
                units="samples",
            )
            if len(onsets) > 0:
                # Prefer librosa onset if it lies close to the energy attack (within 30 ms)
                diffs = np.abs(onsets - onset_sample)
                closest_idx = int(np.argmin(diffs))
                if diffs[closest_idx] <= int(0.03 * sr):
                    return int(onsets[closest_idx])
        except Exception:
            pass

    return int(onset_sample)


def extract_tap_window(
    signal: np.ndarray,
    sr: int = 16000,
    pre_ms: float = 10.0,
    post_ms: float = 190.0,
    onset_sample: int | None = None,
    method: str = "hybrid",
    energy_threshold_ratio: float = 0.15,
) -> np.ndarray:
    """Slice [-pre_ms, +post_ms] around detected tap onset, zero-padding at boundaries."""
    signal = np.asarray(signal, dtype=np.float32)
    pre_samples = int(round(sr * pre_ms / 1000.0))
    post_samples = int(round(sr * post_ms / 1000.0))
    target_len = pre_samples + post_samples

    if signal.size == 0:
        return np.zeros(target_len, dtype=np.float32)

    if onset_sample is None:
        onset_sample = detect_onset(
            signal,
            sr=sr,
            method=method,
            energy_threshold_ratio=energy_threshold_ratio,
        )

    start = onset_sample - pre_samples
    end = onset_sample + post_samples

    out = np.zeros(target_len, dtype=np.float32)
    src_start = max(0, start)
    src_end = min(signal.size, end)
    dst_start = src_start - start
    dst_end = dst_start + (src_end - src_start)
    if src_end > src_start:
        out[dst_start:dst_end] = signal[src_start:src_end]
    return out


def preprocess_waveform(
    signal: np.ndarray,
    sr: int = 16000,
    cfg: AudioConfig | None = None,
) -> np.ndarray:
    """Full preprocessing pipeline: resample -> 80 Hz HPF -> 200 ms onset window -> [-1, 1] norm."""
    cfg = cfg or AudioConfig()
    audio = np.asarray(signal, dtype=np.float32)
    if audio.ndim == 2:
        audio = np.mean(audio, axis=1)
    if sr != cfg.sample_rate and audio.size > 0:
        audio = librosa.resample(audio, orig_sr=sr, target_sr=cfg.sample_rate).astype(np.float32)

    filtered = highpass_filter(
        audio,
        sr=cfg.sample_rate,
        cutoff_hz=cfg.highpass_hz,
        order=cfg.highpass_order,
    )
    window = extract_tap_window(
        filtered,
        sr=cfg.sample_rate,
        pre_ms=cfg.pre_onset_ms,
        post_ms=cfg.post_onset_ms,
        method=cfg.onset_method,
        energy_threshold_ratio=cfg.energy_threshold_ratio,
    )
    return normalize_amplitude(window)


def preprocess_file(path: str | Path, cfg: AudioConfig | None = None) -> np.ndarray:
    """Load an audio file from disk and run full preprocessing."""
    cfg = cfg or AudioConfig()
    audio, sr = load_audio(path, target_sr=cfg.sample_rate)
    return preprocess_waveform(audio, sr=sr, cfg=cfg)


def extract_multi_tap_windows(
    path: str | Path,
    cfg: AudioConfig | None = None,
    max_taps: int = 4,
    min_sep_ms: float = 320.0,
) -> list[np.ndarray]:
    """Extract up to max_taps distinct 200 ms tap windows from a multi-tap recording."""
    cfg = cfg or AudioConfig()
    audio, sr = load_audio(path, target_sr=cfg.sample_rate)
    filtered = highpass_filter(
        audio,
        sr=cfg.sample_rate,
        cutoff_hz=cfg.highpass_hz,
        order=cfg.highpass_order,
    )
    frame_len = max(16, int(round(0.005 * cfg.sample_rate)))
    hop_len = max(8, int(round(0.001 * cfg.sample_rate)))
    if filtered.size < frame_len:
        return [extract_tap_window(filtered, sr=cfg.sample_rate, pre_ms=cfg.pre_onset_ms, post_ms=cfg.post_onset_ms)]

    rms = _short_time_rms(filtered, frame_len=frame_len, hop_len=hop_len)
    max_rms = float(np.max(rms))
    if max_rms <= 1e-8:
        return [np.zeros(cfg.window_samples, dtype=np.float32)]

    min_dist_frames = max(1, int(round((min_sep_ms / 1000.0) * cfg.sample_rate / hop_len)))
    peaks, _ = find_peaks(
        rms,
        height=0.25 * max_rms,
        distance=min_dist_frames,
        prominence=0.18 * max_rms,
    )
    if len(peaks) == 0:
        return [
            normalize_amplitude(
                extract_tap_window(
                    filtered,
                    sr=cfg.sample_rate,
                    pre_ms=cfg.pre_onset_ms,
                    post_ms=cfg.post_onset_ms,
                    method=cfg.onset_method,
                    energy_threshold_ratio=cfg.energy_threshold_ratio,
                )
            )
        ]
    if len(peaks) > max_taps:
        top_idx = np.argsort(rms[peaks])[::-1][:max_taps]
        peaks = np.sort(peaks[top_idx])

    windows: list[np.ndarray] = []
    max_back = int(round(0.040 * cfg.sample_rate / hop_len))
    for p in peaks:
        p_int = int(p)
        local_thresh = max(1e-7, float(rms[p_int]) * cfg.energy_threshold_ratio)
        onset_frame = p_int
        while onset_frame > max(0, p_int - max_back) and rms[onset_frame - 1] >= local_thresh:
            onset_frame -= 1
        win = extract_tap_window(
            filtered,
            sr=cfg.sample_rate,
            pre_ms=cfg.pre_onset_ms,
            post_ms=cfg.post_onset_ms,
            onset_sample=onset_frame * hop_len,
        )
        windows.append(normalize_amplitude(win))
    return windows
