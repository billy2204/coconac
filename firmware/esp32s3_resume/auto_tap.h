#pragma once
#include "live_taps.h"
#include "tap_gate.h"

namespace auto_tap {
static constexpr unsigned kScanWindow = 48000; // 3.0 s sliding window
static constexpr unsigned kScanStep = 6400;    // 0.4 s stride
static constexpr unsigned kDedupGap = 4800;    // 0.3 s minimum between distinct taps
static constexpr unsigned kBuzzerMute = 9600;  // 0.6 s mute after buzzer beep
static constexpr uint32_t kFruitTimeoutMs = 10000;

static int32_t* slots = nullptr;
static float* work = nullptr;
static float tapA[7][3] = {};
static float tapB[7][3] = {};
static unsigned tapCount = 0;
static uint64_t nextScanSample = 0;
static uint64_t lastTapSample = 0;
static uint64_t muteUntilSample = 0;
static unsigned fruitId = 1000;
static uint32_t lastTapMs = 0;
static uint32_t noticeUntilMs = 0;
static uint64_t lastNoticeSample = 0;
static bool activeFruit = false;
static bool enabled = false;

static bool begin() {
  slots = (int32_t*)heap_caps_malloc(kScanWindow * sizeof(int32_t), capabilities(1));
  work = (float*)heap_caps_malloc((kScanWindow + 2 * (kScanWindow / 16)) * sizeof(float), capabilities(1));
  if (!slots || !work) return false;
  nextScanSample = kScanWindow;
  lastTapSample = 0;
  muteUntilSample = 0;
  tapCount = 0;
  activeFruit = false;
  enabled = true;
  return true;
}

static void resetFruit() {
  activeFruit = false;
  tapCount = 0;
  lastTapMs = 0;
}

static uint8_t argmax3(const float p[3]) {
  uint8_t best = 0;
  if (p[1] > p[best]) best = 1;
  if (p[2] > p[best]) best = 2;
  return best;
}

static void tick() {
  if (!enabled || !ready || !dual::enabled || !microphone.active()) return;
  if (live::state != live::State::Idle) return;

  auto st = microphone.stats();
  if (st.warmup_left || st.retained < kScanWindow || st.samples < nextScanSample) return;
  nextScanSample = st.samples + kScanStep;

  if (activeFruit && millis() - lastTapMs > kFruitTimeoutMs) {
    resetFruit();
    oled_show_boot_status();
  }
  if (noticeUntilMs && int32_t(millis() - noticeUntilMs) >= 0) {
    noticeUntilMs = 0;
    if (activeFruit && tapCount) oled_show_tap_progress(tapCount, tapCount < 5 ? 5 : 7);
    else if (g_has_last_result) oled_show_result(g_last_src, g_last_pred, g_last_probs, 0, g_last_total_ms);
    else oled_show_boot_status();
  }

  uint64_t winStart = 0;
  if (!microphone.latest(kScanWindow, slots, winStart)) return;

  int64_t dspStart = esp_timer_get_time();
  auto d = coco_live::detect(slots, kScanWindow, work, work + kScanWindow, work + kScanWindow + kScanWindow / 16);

  // Show helpful transient feedback when a tap is rejected before coconut inference.
  if (d.count == 0) {
    if (d.clipped > 0 && st.samples > lastNoticeSample + 24000) {
      lastNoticeSample = st.samples;
      oled_show_status("GÕ NHẸ LẠI", "Âm quá lớn / bị rè");
      noticeUntilMs = millis() + 2500;
      Serial.println("AUTOREJECT reason=clipped");
    } else if (d.low_frequency > 0 && st.samples > lastNoticeSample + 32000) {
      lastNoticeSample = st.samples;
      oled_show_status("KIỂM MIC", "Nhiễu trầm / che mic");
      noticeUntilMs = millis() + 2500;
      Serial.println("AUTOREJECT reason=low_frequency");
    }
    return;
  }
  if (d.low_frequency > d.count) {
    if (st.samples > lastNoticeSample + 32000) {
      lastNoticeSample = st.samples;
      oled_show_status("KIỂM MIC", "Nhiễu trầm / che mic");
      noticeUntilMs = millis() + 2500;
      Serial.println("AUTOREJECT reason=low_frequency");
    }
    return;
  }

  bool gotNewTap = false;
  bool rejectedNonCoconut = false;
  uint16_t lastInferMs = 0;
  for (unsigned i = 0; i < d.count; ++i) {
    uint64_t absOnset = winStart + d.onset[i];
    if (absOnset <= muteUntilSample) continue;
    if (lastTapSample && absOnset <= lastTapSample + kDedupGap) continue;
    if (!coco_live::feature(work, kScanWindow, d.onset[i], window, features, *mel)) continue;
    if (!coco_live::passSpectrum(features)) {
      lastTapSample = absOnset;
      rejectedNonCoconut = true;
      continue;
    }

    uint16_t dspMs = uint16_t((esp_timer_get_time() - dspStart) / 1000);
    float a[3] = {}, b[3] = {};
    dual::Timing cost{};
    if (!dual::infer(features, a, b, cost)) continue;
    uint16_t inferMs = uint16_t(cost.wall / 1000);
    uint16_t totalMs = dspMs + inferMs;
    lastInferMs = inferMs;

    float avg[3] = {0.5f * (a[0] + b[0]), 0.5f * (a[1] + b[1]), 0.5f * (a[2] + b[2])};
    uint8_t tapCls = argmax3(avg);

    // Valid coconut tap detected: send immediately to app over BLE!
    lastTapSample = absOnset;
    lastTapMs = millis();
    if (!activeFruit || tapCount >= 7) {
      ++fruitId;
      tapCount = 0;
      activeFruit = true;
    }

    if (tapCount < 7) {
      memcpy(tapA[tapCount], a, sizeof(a));
      memcpy(tapB[tapCount], b, sizeof(b));
      ++tapCount;
      gotNewTap = true;
      Serial.printf("AUTOTAP id=%u tap=%u/5 cls=%u p=%.3f,%.3f,%.3f dsp=%ums inf=%ums\n",
                    fruitId, tapCount, tapCls, avg[0], avg[1], avg[2], dspMs, inferMs);
      coco_info::sendInference(tapCls, avg, 0, dspMs, inferMs, totalMs);
      if (tapCount < 5) {
        oled_show_tap_progress(tapCount, 5);
        buzzer_tone(2400, 45);
        muteUntilSample = microphone.stats().samples + kBuzzerMute;
      }
    }
    if (tapCount >= 5) break;
  }

  if (!gotNewTap) {
    if (rejectedNonCoconut) {
      oled_show_status("KHÔNG DỪA", "Không phải tiếng dừa");
      noticeUntilMs = millis() + 2500;
      Serial.println("AUTOREJECT reason=not_coconut");
    }
    return;
  }
  noticeUntilMs = 0;
  unsigned nTaps = activeFruit ? tapCount : 0;
  if (nTaps < 5) return;

  // Policy "Can bang A" (validated on 3-fold OOF: 73.0% coverage, 87.5% cond_acc, 51.3% young cov):
  // 50/50 averaged Spatial8k + DS8k probabilities, mean >= 0.58, margin >= 0.15,
  // >= 4/5 tap agreement (or >= 5/7 at 7 taps), and both models agree on mean class.
  float meanA[3] = {}, meanB[3] = {}, meanAvg[3] = {};
  for (unsigned i = 0; i < nTaps; ++i) {
    for (unsigned c = 0; c < 3; ++c) {
      meanA[c] += tapA[i][c] / float(nTaps);
      meanB[c] += tapB[i][c] / float(nTaps);
      meanAvg[c] += 0.5f * (tapA[i][c] + tapB[i][c]) / float(nTaps);
    }
  }
  uint8_t topA = argmax3(meanA);
  uint8_t topB = argmax3(meanB);
  uint8_t top = argmax3(meanAvg);
  float second = 0.0f;
  for (unsigned c = 0; c < 3; ++c) if (c != top && meanAvg[c] > second) second = meanAvg[c];
  float margin = meanAvg[top] - second;

  unsigned agreeCount = 0;
  for (unsigned i = 0; i < nTaps; ++i) {
    float pTap[3] = {0.5f*(tapA[i][0]+tapB[i][0]), 0.5f*(tapA[i][1]+tapB[i][1]), 0.5f*(tapA[i][2]+tapB[i][2])};
    if (argmax3(pTap) == top) ++agreeCount;
  }
  float agreement = float(agreeCount) / float(nTaps);
  float reqAgree = (nTaps < 7) ? 0.80f : (5.0f / 7.0f - 1e-4f);
  bool conflict = (topA != topB);
  bool accepted = (!conflict && meanAvg[top] >= 0.58f && margin >= 0.15f && agreement >= reqAgree);
  int label = accepted ? int(top) : -1;
  bool needMore = (!accepted && nTaps < 7);

  Serial.printf("AUTOFRUIT id=%u state=%s class=%d taps=%u conflict=%u agreement=%.4f p=%.4f,%.4f,%.4f\n",
                fruitId, accepted ? "accepted" : (needMore ? "more" : "uncertain"),
                label, nTaps, unsigned(conflict), agreement,
                meanAvg[0], meanAvg[1], meanAvg[2]);

  if (accepted || !needMore) {
    float uncertain[3] = {0, 0, 0};
    unsigned cls = accepted ? top : 0;
    const float* probs = accepted ? meanAvg : uncertain;
    int pct = int(lrintf(probs[cls] * 100.0f));
    oled_show_result("AUTO", cls, probs, 0.0f, float(lastInferMs));
    buzzer_beep_result(cls, pct);
    muteUntilSample = microphone.stats().samples + kBuzzerMute;
    resetFruit();
  } else {
    oled_show_tap_progress(nTaps, 7);
    buzzer_tone(2000, 45);
    muteUntilSample = microphone.stats().samples + kBuzzerMute;
  }
}
}
