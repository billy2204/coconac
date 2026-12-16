// Exercise the firmware command handlers with an in-memory mic and deterministic
// scores. These are state-machine fixtures only, never classified fruit data.
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
#include "live_taps.h"
#include "fruit_session.h"
namespace coco_audio {
struct I2SInput {
  struct Stats {
    bool active=true;
    unsigned warmup_left=0;
    uint64_t samples=0;
    unsigned read_errors=0, dma_overflows=0;
  } s;
  std::vector<int32_t> slots;
  unsigned rate=16000;
  unsigned sampleRate()const{return rate;}
  Stats stats() { return s; }
  bool copyRange(uint64_t first, unsigned n, int32_t* dst) {
    if(first+n>slots.size()) return false;
    std::copy_n(slots.data()+first,n,dst);
    return true;
  }
};
}
struct Output {
  std::string line;
  void println(const char* x) { line=x; }
  void println() {}
  void printf(const char* fmt, ...) {
    char b[512]; va_list args;
    va_start(args,fmt); vsnprintf(b,sizeof b,fmt,args); va_end(args);
    line=b;
  }
  void expect(const char* part) {
    if(line.find(part)==std::string::npos) {
      fprintf(stderr,"Expected %s in %s\n",part,line.c_str());
      abort();
    }
  }
} Serial;
static coco_audio::I2SInput microphone;
static coco::FloatFruitSession cache;
static auto* session=&cache;
static bool lastFeatureReady=true, fail=false;
static float window[3200], features[800], confidence=0.9f;
static coco_resume::MelWork storage;
static auto* mel=&storage;
static uint8_t transport[96000];
static unsigned invokes=0;
static bool invoke(const float* f,float* scores,uint32_t& elapsed) {
  for(unsigned i=0;i<800;++i) assert(std::isfinite(f[i]));
  ++invokes; elapsed=1;
  scores[0]=confidence; scores[1]=1-confidence; scores[2]=0;
  return !fail;
}
static bool inferTap(const float* f,uint32_t& elapsed) {
  float p[3];
  return invoke(f,p,elapsed) && session->submit(p,p);
}
static int capabilities(int i) { return i; }
static void* heap_caps_malloc(unsigned n,int) { return malloc(n); }
static void heap_caps_free(void* p) { free(p); }
static int64_t clockUs=0;
static int64_t esp_timer_get_time() { return clockUs; }
static void delay(int) {}
static unsigned displays=0,beeps=0,clears=0;
static void clearLiveDisplay(){++clears;}
static int displayed=-1;
static void oled_show_result(const char* source,uint8_t cls,const float* probs,float,float) {
  assert(std::string(source)=="LIVE" && cls<3);
  displayed=int(lrintf(probs[cls]*100));
  ++displays;
}
static void buzzer_beep_result(uint8_t cls,int pct) {
  assert(cls<3 && pct==displayed);
  ++beeps;
}
#include "live_session.h"

static void append(unsigned taps, bool echo=false, bool clip=false, bool gap=false) {
  auto& x=microphone.slots;
  unsigned start=x.size(), n=8000*(taps+1);
  x.resize(start+n);
  for(unsigned i=0;i<n;++i) x[start+i]=(i%2?1:-1)*65536;
  for(unsigned k=0;k<taps;++k) {
    unsigned p=start+4000+k*8000;
    for(int j=0;j<1600;++j) {
      int32_t y=int32_t(5e8*std::sin(j*0.18)*std::exp(-j/240.));
      x[p+j]+=y;
      if(echo) x[p+2400+j]+=y/2;
    }
    if(clip) x[p+8]=INT32_MIN;
    if(gap) std::fill_n(x.data()+p+800,64,0);
  }
  microphone.s.samples=x.size();
}
// A damped single sine is an intentional negative control for the learned veto.
// Isolate enqueue, resume, and scoring with a stub only in state-machine tests.
static bool acceptFixture(const float*) { return true; }
int main() {
  int32_t quality[3200]={};
  assert(!coco_live::supportedBand(quality,3200));
  for(unsigned i=0;i<3200;++i)quality[i]=int32_t(2e8*std::sin(i*2*3.141592653589793*1000/16000));
  assert(coco_live::supportedBand(quality,3200));
  for(unsigned i=0;i<3200;++i)quality[i]=int32_t(2e8*std::sin(i*2*3.141592653589793*20/16000));
  assert(!coco_live::supportedBand(quality,3200));
  const auto noiseStart=microphone.slots.size();
  live::begin(901,false);append(5);
  for(unsigned i=noiseStart;i<microphone.slots.size();++i)microphone.slots[i]+=1000000000;
  live::end<acceptFixture>(901);Serial.expect("ERR live_mic_low_band");
  assert(live::state==live::State::Idle && session->count()==0 && !invokes);
  assert(live::lastLowFrequency>0);
  microphone.rate=48000;
  live::begin(100,false);Serial.expect("ERR live_mic_rate");
  assert(live::state==live::State::Idle && session->count()==0);
  microphone.rate=16000;
  live::begin(42,false); append(2); live::end(42);
  Serial.expect("taps=0 new=0 spectrum_rejected=2");
  live::cancel();
  live::begin(1,false);
  live::end<acceptFixture>(1); Serial.expect("too_short");
  live::end<acceptFixture>(2); Serial.expect("live_state");
  append(0); live::end<acceptFixture>(1); Serial.expect("class=-1 taps=0");
  live::begin(2,true); Serial.expect("live_state");
  live::begin(1,true); append(2,true); live::end<acceptFixture>(1);
  Serial.expect("insufficient class=-1 taps=2");
  assert(!invokes && displays==0 && beeps==0);
  live::begin(1,true); append(3); live::end<acceptFixture>(1);
  Serial.expect("accepted class=0 taps=5"); assert(invokes==5);
  assert(displays==1 && beeps==1 && displayed==90);
  assert(live::outcome.class_id==0 && live::outcome.taps==5 && !live::outcome.more);
  auto beforeClear=clears;
  // A new fruit and an END crossing expiry must never expose the prior label.
  live::begin(555,false);
  clockUs=live::kRecordUs+1;
  live::end(555);
  Serial.expect("ERR live_expired");
  assert(live::outcome.class_id==-1 && live::outcome.taps==0);
  assert(live::state==live::State::Idle && session->count()==0);
  clockUs=0;

  confidence=0.55f;
  live::begin(2,false); append(5); live::end<acceptFixture>(2);
  Serial.expect("uncertain class=-1 taps=5"); assert(invokes==10);
  assert(clears>beforeClear);
  assert(displays==1 && beeps==1);
  live::begin(2,true); append(2); live::end<acceptFixture>(2);
  Serial.expect("uncertain class=-1 taps=7"); assert(invokes==12);
  assert(displays==2 && beeps==2 && displayed==0);
  assert(live::outcome.class_id==-1 && live::outcome.taps==7 && !live::outcome.more);
  live::begin(2,true); Serial.expect("live_state");
  live::begin(3,false); append(8); live::end<acceptFixture>(3);
  Serial.expect("too_many_taps"); assert(invokes==12);
  live::begin(4,false); append(1,false,true); live::end<acceptFixture>(4);
  Serial.expect("clipped=1"); Serial.expect("taps=0");
  live::begin(4,true); append(1,false,false,true); live::end<acceptFixture>(4);
  Serial.expect("dropout=1"); Serial.expect("taps=0");
  live::cancel(); live::end<acceptFixture>(4); Serial.expect("live_state");
  live::begin(5,false); ++microphone.s.dma_overflows; live::end<acceptFixture>(5);
  Serial.expect("capture_gap");
  beforeClear=clears;
  live::begin(6,false); append(40); live::end<acceptFixture>(6);
  Serial.expect("expired");
  assert(clears>beforeClear);
  live::begin(7,false); append(5); fail=true; live::end<acceptFixture>(7);
  Serial.expect("ERR live_inference"); assert(live::state==live::State::Idle);
  // A disagreement must keep a confident Spatial result open for two new taps.
  live::cancel(); session->begin(8);
  float primary[3]={.9f,.05f,.05f}, other[3]={.45f,.55f,0};
  for(unsigned i=0;i<5;++i) assert(session->enqueue(8,i,features,true));
  assert(session->finish(8));
  float bad[3]={NAN,0,0};
  assert(!session->submit(primary,bad));
  assert(session->submit(primary,other));
  assert(!session->submit(primary));
  for(unsigned i=1;i<5;++i) assert(session->submit(primary,other));
  auto first=session->result();
  assert(first.class_id==-1 && first.conflict && first.taps==5);
  assert(session->resume(8));
  for(unsigned i=5;i<7;++i) assert(session->enqueue(8,i,features,true));
  assert(session->finish(8));
  for(unsigned i=5;i<7;++i) assert(session->submit(primary,primary));
  assert(!session->next() && session->result().class_id==0);
  assert(!session->result().conflict && !session->resume(8));
  unsigned id=0;
  for(const char* badId: {"","0","-1","+1","11x","1 2","4294967296","4294967297"})
    assert(!live::parseId(badId,id));
  assert(live::parseId("4294967295",id) && id==UINT32_MAX);
  live::begin(90,false);
  clockUs=20000001;
  live::expire();
  assert(live::state==live::State::Idle && session->count()==0);
  live::end(90); Serial.expect("ERR live_expired");
  live::begin(91,false);
  append(3); live::end<acceptFixture>(91);
  assert(session->count()==3 && live::state==live::State::Waiting);
  clockUs+=60000001;
  live::begin(91,true); Serial.expect("ERR live_expired");
  live::begin(92,false); Serial.expect("retained_taps=0");
  live::cancel();
  float dissent[3]={.01f,.98f,.01f}, tie[3]={.5f,.5f,0}, malformed[3]={.05f,.05f,.05f};
  for(const float* split: {dissent,tie}) {
    session->begin(93);
    for(unsigned i=0;i<5;++i) assert(session->enqueue(93,i,features,true));
    assert(session->finish(93));
    assert(!session->submit(malformed,primary));
    for(unsigned i=0;i<5;++i) assert(session->submit(i==2?split:primary,primary));
    auto five=session->result();
    assert(!five.conflict && five.class_id==-1 && five.agreement==.8f);
    for(unsigned i=5;i<7;++i) {
      assert(session->resume(93) && session->enqueue(93,i,features,true));
      assert(session->finish(93) && session->submit(primary,primary));
      assert(!session->next() && session->result().class_id==(i==6?0:-1));
    }
  }
  puts("PASS");
}
