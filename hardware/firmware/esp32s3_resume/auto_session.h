#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include "tap_profiles.h"

namespace coco_auto {
// Mean squared distance to the nearest development fruit's log-Mel spectrum.
// This is a range check, not a class vote or a calibrated confidence.
inline float profileDistance(const float* f) {
  float bands[40]={};
  for (unsigned b=0;b<40;b++) {
    for (unsigned t=0;t<20;t++) bands[b]+=f[b*20+t];
    bands[b]/=20.f;
    if (!std::isfinite(bands[b])) return INFINITY;
  }
  float best=INFINITY;
  for (const auto& ref:kProfiles) {
    float sum=0;
    for (unsigned b=0;b<40;b++) {
      const float diff=bands[b]-ref[b];
      sum+=diff*diff;
    }
    best=std::min(best,sum/40.f);
  }
  return best;
}

inline unsigned top(const float p[3]) {
  unsigned i=p[1]>p[0]?1:0;
  return p[2]>p[i]?2:i;
}

enum class State { Collect, More, Result, Retry };
struct Decision {
  State state=State::Collect;
  int label=-1;
  unsigned supported=0;
  bool conflict=false;
  float mean[3]={}, agreement=0;
};

struct Session {
  unsigned id=1, count=0;
  uint32_t lastMs=0;
  uint64_t resumeAt=0;
  bool showNextPending=false;
  float sumA[3]={}, sumB[3]={};
  unsigned votes[3]={}, supported=0;
  uint32_t sumDspMs=0, sumInferMs=0;

  unsigned target() const { return count<5?5:7; }
  bool eligible(uint64_t onset) const { return onset>=resumeAt; }

  void clear(uint64_t first) {
    showNextPending=false;
    count=supported=lastMs=0;
    sumDspMs=sumInferMs=0;
    resumeAt=first;
    for(unsigned c=0;c<3;c++) { sumA[c]=sumB[c]=0; votes[c]=0; }
  }
  bool expire(uint32_t now,uint64_t sample) {
    if(!count || uint32_t(now-lastMs)<10000) return false;
    clear(sample);
    return true;
  }
  void finish(const Decision& d,uint64_t sample) {
    if(!count || (d.state!=State::Result && d.state!=State::Retry)) return;
    clear(sample+24000);
    if(d.state==State::Result && d.label>=0 && d.label<3) {
      ++id;
      showNextPending=true;
    }
  }
  // Use the existing post-result mute interval, even without a subsequent tap.
  bool takeNextReady(uint64_t sample) {
    if(!showNextPending || sample<resumeAt) return false;
    showNextPending=false;
    return true;
  }

  Decision add(const float a[3],const float b[3],bool inRange,uint32_t now) {
    ++count;
    lastMs=now;
    if(inRange) {
      ++supported;
      float pair[3];
      for(unsigned c=0;c<3;c++) {
        sumA[c]+=a[c]; sumB[c]+=b[c]; pair[c]=a[c]+b[c];
      }
      ++votes[top(pair)];
    }
    Decision d;
    d.supported=supported;
    if(count<5) return d;
    d.state=count<7?State::More:State::Retry;
    if(supported<5) return d;
    for(unsigned c=0;c<3;c++) d.mean[c]=(sumA[c]+sumB[c])/(2.f*supported);
    const unsigned cls=top(d.mean);
    d.conflict=top(sumA)!=top(sumB);
    d.agreement=float(votes[cls])/supported;
    const float other=std::max(d.mean[(cls+1)%3],d.mean[(cls+2)%3]);
    const bool agrees=supported==7?votes[cls]>=5:votes[cls]*5>=supported*4;
    if(!d.conflict && agrees && d.mean[cls]>=.58f && d.mean[cls]-other>=.15f) {
      d.label=int(cls);
      d.state=State::Result;
    }
    return d;
  }
};
}
