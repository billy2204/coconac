"""Export exact Sparse CSR Mel filterbank, Hann window, and Butterworth SOS tables for ESP32-S3."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import librosa
import numpy as np
from scipy.signal import butter, get_window

from coco.config import AudioConfig, FeatureConfig


def compute_butterworth_sos(audio_cfg: AudioConfig) -> np.ndarray:
    """Compute 2nd-order section coefficients [b0, b1, b2, a1, a2] (with a0=1) for esp-dsp dsps_biquad_f32."""
    sos = butter(
        audio_cfg.highpass_order,
        audio_cfg.highpass_hz / (0.5 * audio_cfg.sample_rate),
        btype="highpass",
        output="sos",
    )
    # scipy sos row: [b0, b1, b2, a0(=1.0), a1, a2] -> esp-dsp expects [b0, b1, b2, a1, a2]
    out = []
    for row in sos:
        a0 = float(row[3])
        out.append([
            float(row[0] / a0),
            float(row[1] / a0),
            float(row[2] / a0),
            float(row[4] / a0),
            float(row[5] / a0),
        ])
    return np.asarray(out, dtype=np.float32)


def compute_sparse_mel_csr(feat_cfg: FeatureConfig, sr: int = 16000) -> dict[str, Any]:
    """Convert librosa Slaney-normalized (40, 257) Mel matrix into compact Sparse CSR arrays."""
    mel_basis = librosa.filters.mel(
        sr=sr,
        n_fft=feat_cfg.n_fft,
        n_mels=feat_cfg.n_mels,
        fmin=feat_cfg.fmin,
        fmax=feat_cfg.fmax,
    ).astype(np.float32)

    row_start: list[int] = []
    row_len: list[int] = []
    first_bin: list[int] = []
    weights: list[float] = []

    for m in range(mel_basis.shape[0]):
        nz = np.where(mel_basis[m] > 0.0)[0]
        row_start.append(len(weights))
        if len(nz) == 0:
            first_bin.append(0)
            row_len.append(0)
        else:
            b0 = int(nz[0])
            b1 = int(nz[-1]) + 1
            # Mel triangular filters are contiguous; store contiguous slice [b0, b1) for SIMD dotprod!
            first_bin.append(b0)
            row_len.append(b1 - b0)
            weights.extend(mel_basis[m, b0:b1].tolist())

    return {
        "n_mels": int(mel_basis.shape[0]),
        "n_bins": int(mel_basis.shape[1]),
        "dense_elements": int(mel_basis.size),
        "sparse_elements": len(weights),
        "row_start": np.asarray(row_start, dtype=np.uint16),
        "row_len": np.asarray(row_len, dtype=np.uint16),
        "first_bin": np.asarray(first_bin, dtype=np.uint16),
        "weights": np.asarray(weights, dtype=np.float32),
    }


def simulate_esp32_log_mel(
    waveform_3200: np.ndarray,
    feat_cfg: FeatureConfig,
    sr: int = 16000,
    norm_mode: str = "raw",
) -> np.ndarray:
    """Bit-accurate Python reference of the 2-for-1 Real-Packed FFT + Sparse Mel ESP32-S3 algorithm."""
    win_len = int(round(sr * feat_cfg.frame_ms / 1000.0))
    hop_len = int(round(sr * feat_cfg.hop_ms / 1000.0))
    n_fft = feat_cfg.n_fft
    n_frames = feat_cfg.target_frames

    # Center padding with n_fft // 2 zeros on both sides (matches librosa center=True, pad_mode='constant')
    pad = n_fft // 2
    padded = np.zeros(len(waveform_3200) + 2 * pad, dtype=np.float32)
    padded[pad : pad + len(waveform_3200)] = waveform_3200[:3200]

    hann = get_window("hann", win_len, fftbins=True).astype(np.float32)
    win_offset = (n_fft - win_len) // 2

    csr = compute_sparse_mel_csr(feat_cfg, sr=sr)
    log_mel = np.empty((feat_cfg.n_mels, n_frames), dtype=np.float32)

    # Process 2 real frames at a time using 1 complex N-pt FFT!
    for pair in range(0, n_frames, 2):
        f0 = np.zeros(n_fft, dtype=np.float32)
        f1 = np.zeros(n_fft, dtype=np.float32)

        s0 = pair * hop_len + win_offset
        f0[win_offset : win_offset + win_len] = padded[s0 : s0 + win_len] * hann
        if pair + 1 < n_frames:
            s1 = (pair + 1) * hop_len + win_offset
            f1[win_offset : win_offset + win_len] = padded[s1 : s1 + win_len] * hann

        z = f0 + 1j * f1
        Z = np.fft.fft(z, n=n_fft)

        p0 = np.empty(n_fft // 2 + 1, dtype=np.float32)
        p1 = np.empty(n_fft // 2 + 1, dtype=np.float32)
        p0[0] = float(Z[0].real ** 2)
        p1[0] = float(Z[0].imag ** 2)
        p0[n_fft // 2] = float(Z[n_fft // 2].real ** 2)
        p1[n_fft // 2] = float(Z[n_fft // 2].imag ** 2)

        k = np.arange(1, n_fft // 2)
        Zk = Z[k]
        Znk = np.conj(Z[n_fft - k])
        X0 = 0.5 * (Zk + Znk)
        X1 = -0.5j * (Zk - Znk)
        p0[1 : n_fft // 2] = (X0.real ** 2 + X0.imag ** 2).astype(np.float32)
        p1[1 : n_fft // 2] = (X1.real ** 2 + X1.imag ** 2).astype(np.float32)

        for m in range(feat_cfg.n_mels):
            st = int(csr["row_start"][m])
            ln = int(csr["row_len"][m])
            b0 = int(csr["first_bin"][m])
            w = csr["weights"][st : st + ln]
            e0 = float(np.dot(p0[b0 : b0 + ln], w))
            log_mel[m, pair] = np.log(max(e0, 0.0) + feat_cfg.log_eps)
            if pair + 1 < n_frames:
                e1 = float(np.dot(p1[b0 : b0 + ln], w))
                log_mel[m, pair + 1] = np.log(max(e1, 0.0) + feat_cfg.log_eps)

    if norm_mode == "peak_db":
        top = float(np.max(log_mel))
        log_mel = ((np.clip(log_mel - top, -14.0, 0.0) / 7.0) + 1.0).astype(np.float32)
    return log_mel


def _fmt_float_array(arr: np.ndarray, per_line: int = 8) -> str:
    flat = arr.reshape(-1)
    lines = []
    for i in range(0, len(flat), per_line):
        chunk = ", ".join(f"{float(v):.8e}f" for v in flat[i : i + per_line])
        lines.append(f"    {chunk}")
    return ",\n".join(lines)


def _fmt_int_array(arr: np.ndarray, per_line: int = 16) -> str:
    flat = arr.reshape(-1)
    lines = []
    for i in range(0, len(flat), per_line):
        chunk = ", ".join(str(int(v)) for v in flat[i : i + per_line])
        lines.append(f"    {chunk}")
    return ",\n".join(lines)


def export_esp32_dsp_header(
    out_header: str | Path,
    audio_cfg: AudioConfig | None = None,
    feat_cfg: FeatureConfig | None = None,
    norm_mode: str = "raw",
) -> dict[str, Any]:
    """Write dsp_tables.h containing SOS biquad, Hann window, and Sparse CSR Mel filterbank."""
    audio_cfg = audio_cfg or AudioConfig()
    feat_cfg = feat_cfg or FeatureConfig()
    sr = audio_cfg.sample_rate
    win_len = int(round(sr * feat_cfg.frame_ms / 1000.0))
    hop_len = int(round(sr * feat_cfg.hop_ms / 1000.0))

    sos = compute_butterworth_sos(audio_cfg)
    hann = get_window("hann", win_len, fftbins=True).astype(np.float32)
    csr = compute_sparse_mel_csr(feat_cfg, sr=sr)
    use_peak_db = 1 if norm_mode == "peak_db" else 0

    code = f"""#ifndef COCO_DSP_TABLES_H_
#define COCO_DSP_TABLES_H_

#include <stdint.h>

#define COCO_SAMPLE_RATE {sr}
#define COCO_WINDOW_SAMPLES {audio_cfg.window_samples}
#define COCO_PRE_ONSET_SAMPLES {audio_cfg.pre_onset_samples}
#define COCO_POST_ONSET_SAMPLES {audio_cfg.post_onset_samples}
#define COCO_N_FFT {feat_cfg.n_fft}
#define COCO_FFT_BINS {feat_cfg.n_fft // 2 + 1}
#define COCO_WIN_LENGTH {win_len}
#define COCO_HOP_LENGTH {hop_len}
#define COCO_WIN_OFFSET {(feat_cfg.n_fft - win_len) // 2}
#define COCO_N_MELS {feat_cfg.n_mels}
#define COCO_TARGET_FRAMES {feat_cfg.target_frames}
#define COCO_LOG_EPS {feat_cfg.log_eps:.1e}f
#define COCO_MEL_NORM_PEAK_DB {use_peak_db}
#define COCO_SOS_SECTIONS {sos.shape[0]}
#define COCO_MEL_SPARSE_LEN {csr['sparse_elements']}

// 4th-order Butterworth High-Pass ({audio_cfg.highpass_hz} Hz @ {sr} Hz) SOS: [b0, b1, b2, a1, a2]
alignas(16) static const float kCocoHpSos[{sos.shape[0]}][5] = {{
"""
    for s_idx in range(sos.shape[0]):
        vals = ", ".join(f"{float(v):.8e}f" for v in sos[s_idx])
        sep = "," if s_idx + 1 < sos.shape[0] else ""
        code += f"    {{{vals}}}{sep}\n"
    code += f"""}};

// {win_len}-point periodic Hann window
alignas(16) static const float kCocoHannWindow[{win_len}] = {{
{_fmt_float_array(hann)}
}};

// Sparse Contiguous CSR Mel Filterbank ({csr['sparse_elements']} weights vs {csr['dense_elements']} dense = {csr['dense_elements'] / max(1, csr['sparse_elements']):.1f}x smaller/faster)
static const uint16_t kCocoMelRowStart[{feat_cfg.n_mels}] = {{
{_fmt_int_array(csr['row_start'])}
}};

static const uint16_t kCocoMelRowLen[{feat_cfg.n_mels}] = {{
{_fmt_int_array(csr['row_len'])}
}};

static const uint16_t kCocoMelFirstBin[{feat_cfg.n_mels}] = {{
{_fmt_int_array(csr['first_bin'])}
}};

alignas(16) static const float kCocoMelWeights[{csr['sparse_elements']}] = {{
{_fmt_float_array(csr['weights'])}
}};

#endif  // COCO_DSP_TABLES_H_
"""
    out = Path(out_header)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(code, encoding="utf-8")
    return {
        "sparse_elements": csr["sparse_elements"],
        "dense_elements": csr["dense_elements"],
        "compression_ratio": round(csr["dense_elements"] / max(1, csr["sparse_elements"]), 2),
    }


def export_esp32_test_vectors(
    out_header: str | Path,
    raw_clip: np.ndarray,
    preproc_wave_3200: np.ndarray,
    expected_q_in_800: np.ndarray,
    expected_q_out: np.ndarray,
    true_label: int,
    sample_id: str = "CAL-TEST",
) -> None:
    """Export embedded real coconut tap test vectors for on-device ESP32-S3 self-test & benchmark."""
    raw_clip = np.asarray(raw_clip, dtype=np.float32)[:6400]
    w3200 = np.asarray(preproc_wave_3200, dtype=np.float32)[:3200]
    qin = np.asarray(expected_q_in_800, dtype=np.int8).reshape(-1)
    qout = np.asarray(expected_q_out, dtype=np.int8).reshape(-1)

    code = f"""#ifndef COCO_TEST_VECTORS_H_
#define COCO_TEST_VECTORS_H_

#include <stdint.h>

#define COCO_TEST_SAMPLE_ID "{sample_id}"
#define COCO_TEST_TRUE_LABEL {int(true_label)}
#define COCO_TEST_RAW_LEN {len(raw_clip)}
#define COCO_TEST_OUT_LEN {len(qout)}

alignas(16) static const float kCocoTestRawAudio[{len(raw_clip)}] = {{
{_fmt_float_array(raw_clip)}
}};

alignas(16) static const float kCocoTestPreprocWave[3200] = {{
{_fmt_float_array(w3200)}
}};

alignas(16) static const int8_t kCocoTestExpectedInputInt8[800] = {{
{_fmt_int_array(qin)}
}};

static const int8_t kCocoTestExpectedOutputInt8[{len(qout)}] = {{
{_fmt_int_array(qout)}
}};

#endif  // COCO_TEST_VECTORS_H_
"""
    out = Path(out_header)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(code, encoding="utf-8")
