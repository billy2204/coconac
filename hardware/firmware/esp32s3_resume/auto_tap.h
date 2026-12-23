#pragma once
#include "live_taps.h"
#include "tap_gate.h"
#include "auto_session.h"
#include "display_override.h"

namespace auto_tap {
static constexpr unsigned kScanWindow=48000, kScanStep=1600;
static constexpr unsigned kDedupGap=3200, kTapMute=1600;
static constexpr unsigned kMaxBufTaps=7, kBufPad=40, kBufLen=3200+2*kBufPad;
static int32_t* slots=nullptr;
static float* work=nullptr;
static float* bufWaves=nullptr;
static unsigned bufCount=0;
static uint32_t bufLastMs=0;
static uint64_t nextScanSample=0, lastTapSample=0;
static coco_auto::Session fruit;
static bool enabled=false;

static bool begin() {
  slots=(int32_t*)heap_caps_malloc(kScanWindow*sizeof(int32_t),capabilities(1));
  work=(float*)heap_caps_malloc((kScanWindow+2*(kScanWindow/16))*sizeof(float),capabilities(1));
  bufWaves=(float*)heap_caps_malloc(kMaxBufTaps*kBufLen*sizeof(float),capabilities(1));
  if(!slots || !work || !bufWaves) return false;
  nextScanSample=kScanWindow;
  bufCount=0;
  enabled=true;
  return true;
}

static bool processBufferedTap(const float* padded, uint32_t now, coco_auto::Decision& r) {
  static constexpr int kTtaShifts[]={0,-8,8,-16,16,-24,24,-32,32,-4,4,-12,12,-20,20,-28,28,-36,36,-6,6,-14,14};
  const int64_t t0=esp_timer_get_time();
  if(!coco_live::feature(padded,kBufLen,160+kBufPad,window,features,*mel)) return false;
  const float distance=coco_auto::profileDistance(features);
  const bool inRange=distance<=coco_auto::kMaxMse;
  uint64_t dspUs=uint64_t(esp_timer_get_time()-t0), inferUs=0;
  float a[3]={}, b[3]={};
  unsigned ttaCount=0;
  for(unsigned si=0;si<sizeof(kTtaShifts)/sizeof(kTtaShifts[0]);++si) {
    if(si>0) {
      const int pos=int(160+kBufPad)+kTtaShifts[si];
      const int64_t f0=esp_timer_get_time();
      if(!coco_live::feature(padded,kBufLen,unsigned(pos),window,features,*mel)) continue;
      dspUs+=uint64_t(esp_timer_get_time()-f0);
    }
    float sa[3]={}, sb[3]={};
    dual::Timing cost{};
    if(!dual::infer(features,sa,sb,cost)) continue;
    inferUs+=cost.wall;
    for(unsigned c=0;c<3;++c){a[c]+=sa[c];b[c]+=sb[c];}
    ++ttaCount;
    if(ttaCount>=5 && (dspUs+inferUs)>=230000ULL) break;
  }
  if(!ttaCount) return false;
  for(unsigned c=0;c<3;++c){a[c]/=float(ttaCount);b[c]/=float(ttaCount);}
  const uint16_t dspMs=uint16_t(dspUs/1000);
  const uint16_t inferMs=uint16_t(inferUs/1000);
  fruit.sumDspMs+=dspMs;
  fruit.sumInferMs+=inferMs;
  float avg[3];
  for(unsigned c=0;c<3;++c) avg[c]=.5f*(a[c]+b[c]);
  r=fruit.add(a,b,inRange,now);
  Serial.printf("AUTOTAP id=%u tap=%u/%u cls=%u p=%.4f,%.4f,%.4f dsp=%ums inf=%ums tta=%u "
                "mse=%.4f in_range=%u a=%.4f,%.4f,%.4f b=%.4f,%.4f,%.4f\n",
                fruit.id,fruit.count,fruit.count<=5?5:7,coco_auto::top(avg),avg[0],avg[1],avg[2],
                dspMs,inferMs,ttaCount,distance,unsigned(inRange),a[0],a[1],a[2],b[0],b[1],b[2]);
  return true;
}

static void tick() {
  if(!enabled || !ready || !dual::enabled || !microphone.active()) return;
  if(live::state!=live::State::Idle) return;
  const auto st=microphone.stats();
  const uint32_t now=millis();
  if((fruit.count && fruit.expire(now,st.samples)) ||
     (!fruit.count && bufCount && uint32_t(now-bufLastMs)>=10000)) {
    bufCount=0;
    fruit.clear(st.samples);
    Serial.printf("AUTOTIMEOUT id=%u\n",fruit.id);
    oled_auto_idle(fruit.id);
    coco_info::idle(fruit.id);
  }
  if(fruit.takeNextReady(st.samples)) {
    oled_auto_idle(fruit.id);
    coco_info::idle(fruit.id);
  }
  if(st.warmup_left || st.retained<kScanWindow || st.samples<nextScanSample) return;
  nextScanSample=st.samples+kScanStep;
  uint64_t winStart=0;
  if(!microphone.latest(kScanWindow,slots,winStart)) return;
  auto d=coco_live::detect(slots,kScanWindow,work,work+kScanWindow,work+kScanWindow+kScanWindow/16);
  if(d.clipped || d.low_frequency || d.dropout)
    Serial.printf("AUTOQUALITY clipped=%u low_frequency=%u dropout=%u\n",d.clipped,d.low_frequency,d.dropout);
  if(d.low_frequency>d.count) return;
  for(unsigned i=0;i<d.count;i++) {
    const uint64_t onset=winStart+d.onset[i];
    if(!fruit.eligible(onset) || (lastTapSample && onset<=lastTapSample+kDedupGap)) continue;
    if(d.onset[i]<160+kBufPad || d.onset[i]+3040+kBufPad>kScanWindow) continue;
    if(!coco_live::feature(work,kScanWindow,d.onset[i],window,features,*mel)) continue;
    const float score=coco_live::spectrumScore(features);
    const bool pass=coco_live::acceptAutoTap(score,work+d.onset[i]-160,d.noise,features);
    lastTapSample=onset;
    Serial.printf("AUTOGATE accepted=%u score=%.3f fallback=%u onset=%llu noise=%.6f\n",
                  unsigned(pass),score,score < -2.2f?2u:unsigned(score<0),
                  (unsigned long long)onset,d.noise);
    if(!pass) continue;

    // Buffer the padded tap window in PSRAM for zero-lag tapping!
    if(bufCount<kMaxBufTaps) {
      memcpy(bufWaves+bufCount*kBufLen, work+d.onset[i]-160-kBufPad, kBufLen*sizeof(float));
      ++bufCount;
      bufLastMs=now;
    }
    const unsigned target=bufCount<=5?5:7;
    if(bufCount<5) {
      oled_show_tap_progress(fruit.id,bufCount,5);
      coco_info::progressStep(fruit.id,bufCount,5);
      buzzer_tone(2400,35);
      fruit.resumeAt=microphone.stats().samples+kTapMute;
      break;
    }

    // Reached >=5 taps: show compact 5/5 progress on 0.91" 128x32 OLED & BLE, then run full TTA!
    oled_show_tap_progress(fruit.id,bufCount,target);
    coco_info::progressStep(fruit.id,bufCount,target);
    using coco_auto::State;
    coco_auto::Decision r{};
    while(fruit.count<bufCount) {
      if(!processBufferedTap(bufWaves+fruit.count*kBufLen,millis(),r)) break;
      if(r.state==State::Result || r.state==State::Retry) break;
    }
    const bool accepted=r.state==State::Result;
    if(fruit.count>=5)
      Serial.printf("AUTOFRUIT id=%u state=%s class=%d taps=%u conflict=%u agreement=%.4f p=%.4f,%.4f,%.4f supported=%u total_dsp=%u total_inf=%u\n",
                    fruit.id,accepted?"accepted":(r.state==State::More?"more":"uncertain"),
                    r.label,fruit.count,unsigned(r.conflict),r.agreement,
                    r.mean[0],r.mean[1],r.mean[2],r.supported,unsigned(fruit.sumDspMs),unsigned(fruit.sumInferMs));
    const uint16_t repDsp=uint16_t(std::min<uint32_t>(fruit.sumDspMs,65535));
    const uint16_t repInf=uint16_t(std::min<uint32_t>(fruit.sumInferMs,65535));
    coco_info::report(fruit,r,repDsp,repInf);
    if(accepted || r.state==State::Retry) {
      oled_auto_result(fruit.id,r.label);
      buzzer_beep_result(accepted?r.label:0,accepted?100:0);
      fruit.finish(r,microphone.stats().samples);
      bufCount=0;
    } else {
      oled_show_tap_progress(fruit.id,bufCount,7);
      buzzer_tone(2000,45);
      fruit.resumeAt=microphone.stats().samples+kTapMute;
    }
    break;
  }
}
}
