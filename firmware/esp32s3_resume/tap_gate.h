#pragma once
#include <cmath>
#include <algorithm>
#include "tap_gate_weights.h"

namespace coco_live {
// Each input is a 40 x 20 log-mel feature. Compare the first 50 ms and
// last 100 ms. The logit is a source discriminator, never a maturity score.
inline float spectrumScore(const float* f) {
  if (!f) return NAN;
  float score=kBias;
  for (unsigned band=0; band<40; ++band) {
    const float* row=f+20*band;
    float attack=0, tail=0;
    for (unsigned i=0; i<5; ++i) attack+=row[i];
    for (unsigned i=10; i<20; ++i) tail+=row[i];
    score+=kWeight[band]*(attack/5.f)+kWeight[band+40]*(tail/10.f);
  }
  return score;
}

inline bool passSpectrum(const float* f) {
  const float score=spectrumScore(f);
  return std::isfinite(score) && score>=0.f;
}

struct GateLimits {
  float lowMidFraction;
  float scoreFloor;
  bool requireDecayRatio;
};
constexpr GateLimits kGate1803{.55f,-4.f,true};
constexpr GateLimits kHandGate{.15f,-5.25f,true};

// Only automatic capture gets this fallback. Keep the original spectral
// decision intact for normal hits and for manual/replay sessions.
// filtered points to the unnormalised 200 ms window, starting 10 ms pre-onset.
// Compare the strongest 5 ms in the attack to both the scan background
// and the final 100 ms. All three measurements use the same filtered units.
inline bool acceptAutoTap(float score, const float* filtered, float noise,
                          const float* logMel=nullptr, GateLimits limits=kHandGate) {
  if (!std::isfinite(score)) return false;
  if (score>=0.f) return true;
  if (score < limits.scoreFloor || !filtered || !(noise>0.f)) return false;
  float peakPower=0.f, tailPower=0.f;
  for (unsigned i=160;i<=800;i+=16) {
    float sum=0.f;
    for (unsigned j=i;j<i+80;++j) sum+=filtered[j]*filtered[j];
    peakPower=std::max(peakPower,sum/80.f);
  }
  for (unsigned i=1600;i<3200;++i) tailPower+=filtered[i]*filtered[i];
  if (!std::isfinite(peakPower) || !std::isfinite(tailPower)) return false;
  if (score>=-2.2f)
    return peakPower>=24.f*24.f*noise*noise && peakPower>=6.f*6.f*(tailPower/1600.f);

  // For lower scores require a higher contrast, a fast decay, and a brief
  // resonant tail concentrated in the lower Mel bands. These heuristics
  // are sensitivity checks only. Maturity is decided downstream.
  if (!logMel || peakPower<32.f*32.f*noise*noise ||
      peakPower<12.f*12.f*(tailPower/1600.f)) return false;
  float attack=0.f, ring=0.f, lowMid=0.f;
  for (unsigned b=0;b<40;++b) {
    for (unsigned t=0;t<7;++t) {
      float energy=std::exp(logMel[20*b+t]);
      if (t<6) attack+=energy;
      if (t>=3) {
        ring+=energy;
        if (b>=2 && b<=10) lowMid+=energy;
      }
    }
  }
  return std::isfinite(attack) && std::isfinite(ring) && ring>0.f &&
         lowMid>=limits.lowMidFraction*ring &&
         (!limits.requireDecayRatio || (attack>=4.f*ring && attack<=250.f*ring));
}
}
