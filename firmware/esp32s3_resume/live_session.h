#pragma once
#include "live_taps.h"
#include "tap_gate.h"

// Included by the sketch after the model and microphone objects. Serial commands
// run on the sole interpreter owner. There is no inference in the RX task.
namespace live {
enum class State { Idle, Recording, Waiting };
static State state=State::Idle;
static unsigned fruit=0;
static coco_audio::I2SInput::Stats start={};

static void cancel() {
  state=State::Idle;
  fruit=0;
  if(session) session=new(session)coco::FloatFruitSession();
}
static void abortWith(const char* reason) {
  cancel();
  Serial.printf("ERR live_%s\n",reason);
}

static void begin(unsigned id, bool more) {
  if(!id || (more ? (state!=State::Waiting || id!=fruit) : state!=State::Idle)) {
    Serial.println("ERR live_state");
    return;
  }
  auto s=microphone.stats();
  if(!s.active || s.warmup_left) { Serial.println("ERR live_mic_not_ready"); return; }
  if(!more) {
    cancel();
    fruit=id;
    session->begin(id);
  } else if(session->count()>=5 && !session->resume(id)) {
    abortWith("resume");
    return;
  }
  start=s;
  state=State::Recording;
  Serial.printf("LISTEN id=%u retained_taps=%u max_ms=20000\n",id,session->count());
}

struct Buffer {
  int32_t* slots;
  float* work;
  explicit Buffer(unsigned n) {
    slots=(int32_t*)heap_caps_malloc(n*sizeof(int32_t),capabilities(1));
    work=(float*)heap_caps_malloc((n+2*(n/16))*sizeof(float),capabilities(1));
  }
  ~Buffer() { heap_caps_free(slots); heap_caps_free(work); }
  coco_live::Detection analyze(unsigned n) {
    return coco_live::detect(slots,n,work,work+n,work+n+n/16);
  }
};

// Detector-only diagnostic for PCM16 development recordings. Never enqueue
// replayed samples into a microphone session.
static void check(unsigned n) {
  Buffer b(n);
  if(!b.slots || !b.work) { Serial.println("ERR check_alloc"); return; }
  for(unsigned i=0;i<n;++i) b.slots[i]=int32_t(((const int16_t*)transport)[i])*65536;
  auto d=b.analyze(n);
  unsigned passed=0;
  for(unsigned i=0;i<d.count;++i) {
    if(!coco_live::feature(b.work,n,d.onset[i],window,features,*mel)) {
      Serial.println("ERR check_feature");
      return;
    }
    if(coco_live::passSpectrum(features)) ++passed;
  }
  Serial.printf("CHECK count=%u passed=%u overflow=%u clipped=%u dropout=%u weak=%u incomplete=%u onsets=",
                d.count,passed,d.overflow,d.clipped,d.dropout,d.weak,d.incomplete);
  for(unsigned i=0;i<d.count;++i) Serial.printf("%s%u",i?",":"",d.onset[i]);
  Serial.println();
}

template<bool (*gate)(const float*) = coco_live::passSpectrum>
static void end(unsigned id) {
  if(state!=State::Recording || id!=fruit) { Serial.println("ERR live_state"); return; }
  auto stop=microphone.stats();
  if(!stop.active || stop.samples<start.samples || stop.read_errors!=start.read_errors ||
     stop.dma_overflows!=start.dma_overflows) { abortWith("capture_gap"); return; }
  uint64_t span=stop.samples-start.samples;
  if(span<6400) { Serial.println("ERR live_too_short"); return; }
  if(span>coco_live::kMaxSamples) { abortWith("expired"); return; }
  unsigned n=unsigned(span);
  unsigned previous=session->count(), accepted=0;
  int64_t t=esp_timer_get_time();
  lastFeatureReady=false;
  coco_live::Detection d;
  {
    Buffer b(n);
    if(!b.slots || !b.work) { abortWith("alloc"); return; }
    if(!microphone.copyRange(start.samples,n,b.slots)) { abortWith("overwritten"); return; }
    d=b.analyze(n);
    if(d.overflow) { abortWith("too_many_taps"); return; }
    for(unsigned i=0;i<d.count;++i) {
      if(!coco_live::feature(b.work,n,d.onset[i],window,features,*mel)) {
        abortWith("features");
        return;
      }
      if(!gate(features)) continue;
      if(previous+accepted>=7) { abortWith("too_many_taps"); return; }
      if(!session->enqueue(id,previous+accepted,features,true)) {
        abortWith("features");
        return;
      }
      ++accepted;
    }
  }
  unsigned dsp=unsigned(esp_timer_get_time()-t);
  unsigned total=session->count(), infer=0;
  int label=-1;
  bool conflict=false;
  float agreement=0;
  if(total>=5) {
    if(!session->finish(id)) { abortWith("finish"); return; }
    while(session->next()) {
      uint32_t elapsed;
      if(!inferTap(session->next(),elapsed)) {
        abortWith("inference");
        return;
      }
      infer+=elapsed;
      delay(1);
    }
    auto r=session->result();
    conflict=r.conflict;
    label=r.class_id;
    agreement=r.agreement;
  }
  bool more=label<0 && total<7;
  const char* status=total<5 ? "insufficient" : label<0 ? "uncertain" : "accepted";
  Serial.printf("LIVE id=%u state=%s class=%d taps=%u new=%u spectrum_rejected=%u more=%u conflict=%u agreement=%.4f noise=%.8g clipped=%u dropout=%u weak=%u incomplete=%u dsp_us=%u invoke_us=%u total_us=%u\n",
                id,status,label,total,accepted,d.count-accepted,more,conflict,agreement,d.noise,d.clipped,d.dropout,
                d.weak,d.incomplete,dsp,infer,unsigned(esp_timer_get_time()-t));
  if(more) state=State::Waiting;
  else cancel();
}
}
