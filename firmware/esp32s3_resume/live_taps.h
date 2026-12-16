#pragma once
#include "audio_pcm.h"
#include "frontend.h"

namespace coco_live {
constexpr unsigned kMaxSamples = 20 * 16000;
constexpr unsigned kSpacingMs = 320;
constexpr unsigned kCapacity = 7;

struct Detection {
  unsigned low_frequency = 0;
  unsigned count = 0, clipped = 0, dropout = 0, weak = 0, incomplete = 0;
  unsigned onset[kCapacity] = {};
  float noise = 0;
  bool overflow = false;
};

// Median 5 ms RMS at 1 ms hops. The scratch buffer can be reused after each call.
inline float median(const float* x, unsigned n, float* tmp) {
  std::copy(x, x+n, tmp);
  std::nth_element(tmp, tmp+n/2, tmp+n);
  return tmp[n/2];
}

// Raw first-difference energy must exceed this fraction of raw window power.
// 4*sin(pi*80/16000)^2, fixed before the prospective background recording.
// This rejects slowly changing/DC-dominated windows before peak normalization.
constexpr float kMinRawVariation=0.0009868792685368858f;
inline bool supportedBand(const int32_t* pcm,unsigned n) {
  if(!pcm || n<2)return false;
  float power=0,changes=0,previous=0;
  for(unsigned i=0;i<n;++i){
    const float value=coco_audio::normalized(pcm[i]);
    power+=value*value;
    if(i){const float difference=value-previous;changes+=difference*difference;}
    previous=value;
  }
  return power>1e-12f && changes>=kMinRawVariation*power;
}

// Caller supplies PSRAM storage for n filtered samples and two n/16 work arrays.
// Preserve the full signed 24-bit signal through the causal training front end.
inline Detection detect(const int32_t* pcm, unsigned n, float* y, float* rms, float* tmp) {
  Detection out;
  if (!pcm || !y || !rms || !tmp || n < 6400 || n > kMaxSamples) return out;
  float z[4] = {};
  for (unsigned i=0; i<n; ++i) {
    float x = coco_audio::normalized(pcm[i]);
    for (unsigned stage=0; stage<2; ++stage) {
      const float* b = coco_resume::kSos + 6*stage;
      float v = b[0]*x + z[2*stage];
      z[2*stage] = (b[1]*x - b[4]*v) + z[2*stage+1];
      z[2*stage+1] = b[2]*x - b[5]*v;
      x = v;
    }
    y[i] = x;
  }
  unsigned frames = 1 + (n-80)/16;
  for (unsigned t=0; t<frames; ++t) {
    float sum = 0;
    for (unsigned j=0; j<80; ++j) sum += y[16*t+j]*y[16*t+j];
    rms[t] = std::sqrt(sum/80.f + 1e-12f);
  }
  out.noise = median(rms, frames, tmp);
  // No peak fallback. Require a transient above global noise, with local rise
  // and decay. Suppress ringing before quality checks to avoid rescuing a
  // clipped strike by accepting a nearby secondary maximum.
  for (unsigned p=1; p+1<frames; ++p) {
    float h = rms[p];
    if (h < std::max(0.0001f, 6.f*out.noise) || h < rms[p-1] || h <= rms[p+1]) continue;
    unsigned lo = p >= kSpacingMs ? p-kSpacingMs+1 : 0;
    unsigned hi = std::min(frames,p+kSpacingMs);
    bool dominant = true;
    for (unsigned j=lo; j<hi; ++j) {
      if (rms[j] > h || (j>p && rms[j]==h)) { dominant=false; break; }
    }
    if (!dominant) continue;
    unsigned q=p;
    while (q && p-q<40 && rms[q-1]>=0.15f*h) --q;
    if (p<110 || p+175>frames || q<10 || q*16+3040>n) {
      ++out.incomplete;
      continue;
    }
    if (h < 4.f*median(rms+p-110,65,tmp) || h < 2.f*median(rms+p+95,80,tmp)) {
      ++out.weak;
      continue;
    }
    unsigned zeros=0, longest=0;
    bool clipped=false;
    for (unsigned i=q*16-160; i<q*16+3040; ++i) {
      int32_t x = coco_audio::pcm24(pcm[i]);
      if (x >= 8388352 || x <= -8388352) clipped=true;
      zeros = x == 0 ? zeros+1 : 0;
      longest = std::max(longest,zeros);
    }
    if (clipped) { ++out.clipped; continue; }
    if (longest>=32) { ++out.dropout; continue; }
    if (!supportedBand(pcm+q*16-160,3200)) { ++out.low_frequency; continue; }
    if (out.count==kCapacity) { out.overflow=true; break; }
    out.onset[out.count++]=q*16;
  }
  return out;
}

inline bool feature(const float* y, unsigned n, unsigned onset, float* window,
                    float* features, coco_resume::MelWork& mel) {
  if (!y || !window || !features || n<3200 || onset<160 || onset>n-3040) return false;
  float peak=0;
  for (unsigned j=0; j<3200; ++j)
    peak=std::max(peak, std::abs(y[onset-160+j]));
  if (!std::isfinite(peak) || peak<=1e-8f) return false;
  for (unsigned j=0; j<3200; ++j) window[j]=y[onset-160+j]/peak;
  return coco_resume::logMel(window,features,mel);
}
}
