#pragma once
#include <cmath>
#include "tap_gate_weights.h"

namespace coco_live {
// Each input is a 40 x 20 log-mel feature. Compare the first 50 ms and
// last 100 ms. The logit is a source discriminator, never a maturity score.
inline bool passSpectrum(const float* f) {
  if (!f) return false;
  float score=kBias;
  for (unsigned band=0; band<40; ++band) {
    const float* row=f+20*band;
    float attack=0, tail=0;
    for (unsigned i=0; i<5; ++i) attack+=row[i];
    for (unsigned i=10; i<20; ++i) tail+=row[i];
    score+=kWeight[band]*(attack/5.f)+kWeight[band+40]*(tail/10.f);
  }
  return std::isfinite(score) && score>=0.f;
}
}
