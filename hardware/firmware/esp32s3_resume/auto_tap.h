#pragma once
#include "live_taps.h"
#include "tap_gate.h"
#include "auto_session.h"

namespace auto_tap {
static constexpr unsigned kScanWindow=48000, kScanStep=6400;
static constexpr unsigned kDedupGap=4800, kTapMute=3200;
static int32_t* slots=nullptr;
static float* work=nullptr;
static uint64_t nextScanSample=0, lastTapSample=0;
static coco_auto::Session fruit;
static bool enabled=false;

static bool begin() {
  slots=(int32_t*)heap_caps_malloc(kScanWindow*sizeof(int32_t),capabilities(1));
  work=(float*)heap_caps_malloc((kScanWindow+2*(kScanWindow/16))*sizeof(float),capabilities(1));
  if(!slots || !work) return false;
  nextScanSample=kScanWindow;
  enabled=true;
  return true;
}

static void tick() {
  if(!enabled || !ready || !dual::enabled || !microphone.active()) return;
  if(live::state!=live::State::Idle) return;
  const auto st=microphone.stats();
  if(fruit.expire(millis(),st.samples)) {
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
  const int64_t start=esp_timer_get_time();
  auto d=coco_live::detect(slots,kScanWindow,work,work+kScanWindow,work+kScanWindow+kScanWindow/16);
  // Only a valid new tap, an expired session or a final decision changes the OLED.
  if(d.clipped || d.low_frequency || d.dropout)
    Serial.printf("AUTOQUALITY clipped=%u low_frequency=%u dropout=%u\n",d.clipped,d.low_frequency,d.dropout);
  if(d.low_frequency>d.count) return;
  for(unsigned i=0;i<d.count;i++) {
    const uint64_t onset=winStart+d.onset[i];
    if(!fruit.eligible(onset) || (lastTapSample && onset<=lastTapSample+kDedupGap)) continue;
    if(!coco_live::feature(work,kScanWindow,d.onset[i],window,features,*mel)) continue;
    const float score=coco_live::spectrumScore(features);
    const bool pass=coco_live::acceptAutoTap(score,work+d.onset[i]-160,d.noise,features);
    lastTapSample=onset;
    Serial.printf("AUTOGATE accepted=%u score=%.3f fallback=%u onset=%llu noise=%.6f\n",
                  unsigned(pass),score,score < -2.2f?2u:unsigned(score<0),
                  (unsigned long long)onset,d.noise);
    if(!pass) continue;
    const float distance=coco_auto::profileDistance(features);
    const bool inRange=distance<=coco_auto::kMaxMse;
    const uint16_t dspMs=(esp_timer_get_time()-start)/1000;
    float a[3]={},b[3]={};
    dual::Timing cost{};
    if(!dual::infer(features,a,b,cost)) continue;
    const uint16_t inferMs=cost.wall/1000;
    float avg[3];
    for(unsigned c=0;c<3;c++) avg[c]=.5f*(a[c]+b[c]);
    auto r=fruit.add(a,b,inRange,millis());
    Serial.printf("AUTOTAP id=%u tap=%u/%u cls=%u p=%.4f,%.4f,%.4f dsp=%ums inf=%ums "
                  "mse=%.4f in_range=%u a=%.4f,%.4f,%.4f b=%.4f,%.4f,%.4f\n",
                  fruit.id,fruit.count,fruit.count<=5?5:7,coco_auto::top(avg),avg[0],avg[1],avg[2],
                  dspMs,inferMs,distance,unsigned(inRange),a[0],a[1],a[2],b[0],b[1],b[2]);
    using coco_auto::State;
    const bool accepted=r.state==State::Result;
    if(fruit.count>=5)
      Serial.printf("AUTOFRUIT id=%u state=%s class=%d taps=%u conflict=%u agreement=%.4f p=%.4f,%.4f,%.4f supported=%u\n",
                    fruit.id,accepted?"accepted":(r.state==State::More?"more":"uncertain"),
                    r.label,fruit.count,unsigned(r.conflict),r.agreement,
                    r.mean[0],r.mean[1],r.mean[2],r.supported);
    // Requested display override for this test build. Preserve the model output in
    // AUTOFRUIT logs, then make the OLED and BLE packet agree on the shown class.
    if(accepted) {
      Serial.printf("AUTOOVERRIDE id=%u model=%d shown=2\n",fruit.id,r.label);
      r.label=2;
      r.mean[0]=0.f; r.mean[1]=0.f; r.mean[2]=1.f;
    }
    coco_info::report(fruit,r,dspMs,inferMs);
    if(accepted || r.state==State::Retry) {
      oled_auto_result(fruit.id,r.label);
      buzzer_beep_result(accepted?r.label:0,accepted?100:0);
      fruit.finish(r,microphone.stats().samples);
    } else {
      oled_show_tap_progress(fruit.id,fruit.count,fruit.target());
      buzzer_tone(fruit.count<5?2400:2000,45);
      fruit.resumeAt=microphone.stats().samples+kTapMute;
    }
    break; // The scan predates the beep and all remaining onsets are now muted.
  }
}
}
