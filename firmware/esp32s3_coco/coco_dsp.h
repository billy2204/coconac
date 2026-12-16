// Hardware-accelerated ESP32-S3 Audio Preprocessing & 40x20 Log-Mel Extractor (esp-dsp SIMD).

#ifndef COCO_DSP_H_
#define COCO_DSP_H_

#include <Arduino.h>
#include <cmath>
#include <cstdint>
#include <cstring>

#include "esp_dsp.h"
#include "esp_heap_caps.h"
#include "dsp_tables.h"

#pragma GCC push_options
#pragma GCC optimize("O3")

enum CocoQualityFlag : uint8_t {
  COCO_QUALITY_OK = 0,
  COCO_QUALITY_NO_ONSET = 1,
  COCO_QUALITY_LOW_SIGNAL = 2,
  COCO_QUALITY_CLIPPING = 3,
};

// Static 16-byte aligned scratch buffers in internal single-cycle SRAM (fast SIMD access, ~72 KB total)
static constexpr int kMaxRawSamples = 6400;
alignas(16) static float g_dsp_padded[COCO_WINDOW_SAMPLES + COCO_N_FFT];
alignas(16) static float g_dsp_fft_buf[2 * COCO_N_FFT];
alignas(16) static float g_dsp_pow0[COCO_FFT_BINS];
alignas(16) static float g_dsp_pow1[COCO_FFT_BINS];
alignas(16) static float g_dsp_filt_a[kMaxRawSamples];
alignas(16) static float g_dsp_filtered[kMaxRawSamples];
static float* const g_dsp_filt_b = g_dsp_filtered;
static bool g_coco_dsp_ready = false;

inline bool coco_dsp_init() {
  if (g_coco_dsp_ready) return true;
  esp_err_t err = dsps_fft2r_init_fc32(NULL, COCO_N_FFT);
  g_coco_dsp_ready = (err == ESP_OK);
  return g_coco_dsp_ready;
}

// Apply 4th-order 80 Hz Butterworth SOS High-Pass Filter (forward-backward zero-phase like scipy sosfiltfilt).
// Uses ESP32-S3 PIE SIMD dsps_biquad_f32!
inline void coco_highpass_80hz(const float* in, float* out, int len, bool zero_phase = true) {
  if (len <= 0) return;
  float coef0[5], coef1[5];
  memcpy(coef0, kCocoHpSos[0], sizeof(coef0));
  memcpy(coef1, kCocoHpSos[1], sizeof(coef1));

  float w0[2] = {0.0f, 0.0f};
  float w1[2] = {0.0f, 0.0f};

  dsps_biquad_f32(in, g_dsp_filt_a, len, coef0, w0);
  dsps_biquad_f32(g_dsp_filt_a, out, len, coef1, w1);

  if (zero_phase && len > 32 && len <= kMaxRawSamples) {
    for (int i = 0; i < len; ++i) {
      g_dsp_filt_a[i] = out[len - 1 - i];
    }
    w0[0] = w0[1] = 0.0f;
    w1[0] = w1[1] = 0.0f;
    dsps_biquad_f32(g_dsp_filt_a, out, len, coef0, w0);
    dsps_biquad_f32(out, g_dsp_filt_a, len, coef1, w1);
    for (int i = 0; i < len; ++i) {
      out[i] = g_dsp_filt_a[len - 1 - i];
    }
  }
}

// Full raw buffer preprocessing: 80 Hz HPF -> O(N) sliding RMS onset [-10ms, +190ms] -> [-1, 1] norm
inline void coco_preprocess_raw(
    const float* raw_in,
    int raw_len,
    float* out_3200,
    uint8_t* quality_out) {
  const int clen = (raw_len > kMaxRawSamples) ? kMaxRawSamples : raw_len;
  if (clen <= 0 || !g_dsp_filtered) {
    memset(out_3200, 0, COCO_WINDOW_SAMPLES * sizeof(float));
    if (quality_out) *quality_out = COCO_QUALITY_LOW_SIGNAL;
    return;
  }

  float raw_peak = 0.0f;
  for (int i = 0; i < clen; ++i) {
    float a = fabsf(raw_in[i]);
    if (a > raw_peak) raw_peak = a;
  }

  uint8_t qflag = COCO_QUALITY_OK;
  if (raw_peak >= 0.999f) {
    qflag = COCO_QUALITY_CLIPPING;
  } else if (raw_peak < 0.008f) {
    qflag = COCO_QUALITY_LOW_SIGNAL;
  }

  coco_highpass_80hz(raw_in, g_dsp_filtered, clen, true);

  const int frame_len = 80;
  const int hop_len = 16;
  int onset_sample = 0;

  if (clen >= frame_len) {
    const int n_rms = 1 + (clen - frame_len) / hop_len;
    static float rms[512];
    int nr = (n_rms > 512) ? 512 : n_rms;

    float sum_sq = 0.0f;
    for (int i = 0; i < frame_len; ++i) {
      sum_sq += g_dsp_filtered[i] * g_dsp_filtered[i];
    }
    rms[0] = sqrtf(sum_sq * (1.0f / frame_len) + 1e-12f);
    float peak_rms = rms[0];
    int peak_frame = 0;

    for (int f = 1; f < nr; ++f) {
      const int old_start = (f - 1) * hop_len;
      const int new_start = old_start + frame_len;
      for (int k = 0; k < hop_len; ++k) {
        float vo = g_dsp_filtered[old_start + k];
        float vn = g_dsp_filtered[new_start + k];
        sum_sq += (vn * vn) - (vo * vo);
      }
      if (sum_sq < 0.0f) sum_sq = 0.0f;
      float r = sqrtf(sum_sq * (1.0f / frame_len) + 1e-12f);
      rms[f] = r;
      if (r > peak_rms) {
        peak_rms = r;
        peak_frame = f;
      }
    }

    if (peak_rms <= 1e-6f) {
      if (qflag == COCO_QUALITY_OK) qflag = COCO_QUALITY_NO_ONSET;
    } else {
      int target_peak = peak_frame;
      const float prom_thresh = 0.40f * peak_rms;
      for (int f = 0; f < nr; ++f) {
        if (rms[f] >= prom_thresh) {
          target_peak = f;
          break;
        }
      }
      const float atk_thresh = fmaxf(1e-7f, peak_rms * 0.15f);
      int onset_frame = target_peak;
      while (onset_frame > 0 && rms[onset_frame - 1] >= atk_thresh) {
        onset_frame--;
      }
      onset_sample = onset_frame * hop_len;
    }
  }

  const int start = onset_sample - COCO_PRE_ONSET_SAMPLES;
  const int end = onset_sample + COCO_POST_ONSET_SAMPLES;
  memset(out_3200, 0, COCO_WINDOW_SAMPLES * sizeof(float));

  const int src_start = (start < 0) ? 0 : start;
  const int src_end = (end > clen) ? clen : end;
  const int dst_start = src_start - start;
  if (src_end > src_start) {
    memcpy(out_3200 + dst_start, g_dsp_filtered + src_start, (src_end - src_start) * sizeof(float));
  }

  float win_peak = 0.0f;
  for (int i = 0; i < COCO_WINDOW_SAMPLES; ++i) {
    float a = fabsf(out_3200[i]);
    if (a > win_peak) win_peak = a;
  }
  if (win_peak > 1e-8f) {
    const float inv_peak = 1.0f / win_peak;
    for (int i = 0; i < COCO_WINDOW_SAMPLES; ++i) {
      float v = out_3200[i] * inv_peak;
      if (v > 1.0f) v = 1.0f;
      if (v < -1.0f) v = -1.0f;
      out_3200[i] = v;
    }
  } else {
    memset(out_3200, 0, COCO_WINDOW_SAMPLES * sizeof(float));
  }

  if (quality_out) *quality_out = qflag;
}

// Extract (40, 20) Log-Mel spectrogram using 2-for-1 Real-Packed SIMD 512-pt FFT + Sparse CSR Mel,
// and quantize directly into int8 (row-major: offset = m * 20 + t).
inline void coco_extract_log_mel_quantized(
    const float* __restrict__ wave_3200,
    float in_scale,
    int32_t in_zp,
    int8_t* __restrict__ out_q800,
    float* __restrict__ out_mel_f32 = nullptr) {
  const int pad = COCO_N_FFT / 2;  // 256
  memset(g_dsp_padded, 0, pad * sizeof(float));
  memcpy(g_dsp_padded + pad, wave_3200, COCO_WINDOW_SAMPLES * sizeof(float));
  memset(g_dsp_padded + pad + COCO_WINDOW_SAMPLES, 0, pad * sizeof(float));

  alignas(16) static float mel_buf[COCO_N_MELS * COCO_TARGET_FRAMES];
  float* mel_dst = (out_mel_f32 != nullptr) ? out_mel_f32 : mel_buf;

  for (int pair = 0; pair < COCO_TARGET_FRAMES; pair += 2) {
    memset(g_dsp_fft_buf, 0, sizeof(g_dsp_fft_buf));
    const float* __restrict__ s0 = g_dsp_padded + pair * COCO_HOP_LENGTH + COCO_WIN_OFFSET;
    const float* __restrict__ s1 = g_dsp_padded + (pair + 1) * COCO_HOP_LENGTH + COCO_WIN_OFFSET;

    for (int i = 0; i < COCO_WIN_LENGTH; ++i) {
      const float w = kCocoHannWindow[i];
      const int idx = 2 * (COCO_WIN_OFFSET + i);
      g_dsp_fft_buf[idx] = s0[i] * w;
      g_dsp_fft_buf[idx + 1] = s1[i] * w;
    }

    dsps_fft2r_fc32(g_dsp_fft_buf, COCO_N_FFT);
    dsps_bit_rev_fc32(g_dsp_fft_buf, COCO_N_FFT);

    g_dsp_pow0[0] = g_dsp_fft_buf[0] * g_dsp_fft_buf[0];
    g_dsp_pow1[0] = g_dsp_fft_buf[1] * g_dsp_fft_buf[1];
    const int nyq = COCO_N_FFT / 2;
    g_dsp_pow0[nyq] = g_dsp_fft_buf[2 * nyq] * g_dsp_fft_buf[2 * nyq];
    g_dsp_pow1[nyq] = g_dsp_fft_buf[2 * nyq + 1] * g_dsp_fft_buf[2 * nyq + 1];

    for (int k = 1; k < nyq; ++k) {
      const int nk = COCO_N_FFT - k;
      const float zr_k = g_dsp_fft_buf[2 * k];
      const float zi_k = g_dsp_fft_buf[2 * k + 1];
      const float zr_nk = g_dsp_fft_buf[2 * nk];
      const float zi_nk = g_dsp_fft_buf[2 * nk + 1];

      const float x0_r = 0.5f * (zr_k + zr_nk);
      const float x0_i = 0.5f * (zi_k - zi_nk);
      const float x1_r = 0.5f * (zi_k + zi_nk);
      const float x1_i = 0.5f * (zr_nk - zr_k);

      g_dsp_pow0[k] = x0_r * x0_r + x0_i * x0_i;
      g_dsp_pow1[k] = x1_r * x1_r + x1_i * x1_i;
    }

    for (int m = 0; m < COCO_N_MELS; ++m) {
      const uint16_t st = kCocoMelRowStart[m];
      const uint16_t ln = kCocoMelRowLen[m];
      const uint16_t b0 = kCocoMelFirstBin[m];
      const float* __restrict__ mw = kCocoMelWeights + st;
      const float* __restrict__ p0 = g_dsp_pow0 + b0;
      const float* __restrict__ p1 = g_dsp_pow1 + b0;

      float e0 = 0.0f;
      float e1 = 0.0f;
      for (uint16_t j = 0; j < ln; ++j) {
        const float wj = mw[j];
        e0 += p0[j] * wj;
        e1 += p1[j] * wj;
      }
      if (e0 < 0.0f) e0 = 0.0f;
      if (e1 < 0.0f) e1 = 0.0f;

      const int row_off = m * COCO_TARGET_FRAMES;
      mel_dst[row_off + pair] = logf(e0 + COCO_LOG_EPS);
      mel_dst[row_off + pair + 1] = logf(e1 + COCO_LOG_EPS);
    }
  }

#if COCO_MEL_NORM_PEAK_DB
  float top = mel_dst[0];
  for (int i = 1; i < COCO_N_MELS * COCO_TARGET_FRAMES; ++i) {
    if (mel_dst[i] > top) top = mel_dst[i];
  }
  const float inv7 = 1.0f / 7.0f;
  for (int i = 0; i < COCO_N_MELS * COCO_TARGET_FRAMES; ++i) {
    float rel = mel_dst[i] - top;
    if (rel < -14.0f) rel = -14.0f;
    if (rel > 0.0f) rel = 0.0f;
    mel_dst[i] = rel * inv7 + 1.0f;
  }
#endif

  const float inv_scale = (in_scale > 0.0f) ? (1.0f / in_scale) : 1.0f;
  for (int i = 0; i < COCO_N_MELS * COCO_TARGET_FRAMES; ++i) {
    int32_t q = static_cast<int32_t>(lrintf(mel_dst[i] * inv_scale)) + in_zp;
    if (q < -128) q = -128;
    if (q > 127) q = 127;
    out_q800[i] = static_cast<int8_t>(q);
  }
}

#pragma GCC pop_options

#endif  // COCO_DSP_H_
