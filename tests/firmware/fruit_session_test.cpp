#include "../../firmware/esp32s3_benchmark/fruit_session.h"
#include <cassert>
#include <limits>
#include <cstdio>
using namespace coco;
int main() {
  FruitSession s; int8_t x[800]{}; const float strong[3]={0.9f,0.05f,0.05f};
  assert(!s.enqueue(1,1,x,true));
  s.begin(10);
  assert(!s.enqueue(11,1,x,true));
  assert(!s.enqueue(10,1,x,false));
  assert(s.rejected()==1);
  assert(!s.enqueue(10,1,x,true));
  assert(s.enqueue(10,2,x,true)); x[0]=99;
  assert(!s.finish(11)); assert(s.finish(10));
  assert(s.next()[0]==0);  // cached input owns its bytes
  assert(!s.enqueue(10,3,x,true));
  float bad[3]={std::numeric_limits<float>::quiet_NaN(),0,0};
  assert(!s.submit(bad)); assert(s.next());
  assert(s.submit(strong)); assert(!s.next()); assert(!s.submit(strong));
  assert(s.result().state==FruitState::Uncertain);
  s.begin(20);
  for(unsigned i=0;i<7;++i) assert(s.enqueue(20,i,x,true));
  assert(!s.enqueue(20,8,x,true)); assert(s.finish(20));
  while(s.next()) assert(s.submit(strong));
  auto r=s.result(); assert(r.state==FruitState::Accepted && r.class_id==0 && r.taps==7);
  assert(s.result().class_id==r.class_id);
  s.begin(30); assert(s.count()==0); assert(s.finish(30));
  assert(s.result().state==FruitState::Uncertain);
  s.begin(40);
  const float other[3]={0.05f,0.9f,0.05f};
  for(unsigned i=0;i<5;++i) assert(s.enqueue(40,i,x,true));
  assert(s.finish(40));
  for(int i=0;i<5;++i) assert(s.submit(i<3?strong:other));
  assert(s.result().state==FruitState::Uncertain); // disagreement, no forced label
  s.begin(50);
  const float weak[3]={0.4f,0.3f,0.3f};
  for(unsigned i=0;i<5;++i) assert(s.enqueue(50,i,x,true));
  assert(s.finish(50)); while(s.next()) assert(s.submit(weak));
  assert(s.result().class_id==-1);
  s.begin(55);
  for(unsigned i=0;i<4;++i) assert(s.enqueue(55,i,x,true));
  assert(s.finish(55)); while(s.next()) assert(s.submit(strong));
  assert(s.result().class_id==-1); assert(!s.resume(56)); assert(s.resume(55));
  assert(s.enqueue(55,4,x,true)); assert(s.finish(55));
  assert(s.submit(strong)); assert(!s.next());
  assert(s.result().class_id==0); assert(!s.resume(55));
  // Five inconclusive taps may become accepted after two new taps.
  s.begin(57);
  const float moderate[3]={0.75f,0.20f,0.05f};
  const float dissent[3]={0.10f,0.85f,0.05f};
  const float extra[3]={0.95f,0.03f,0.02f};
  for(unsigned i=0;i<5;++i) assert(s.enqueue(57,i,x,true));
  assert(s.finish(57));
  for(int i=0;i<5;++i) assert(s.submit(i<4?moderate:dissent));
  assert(s.result().class_id==-1); assert(s.resume(57));
  assert(!s.enqueue(57,4,x,true)); // duplicate from first batch
  assert(s.enqueue(57,5,x,true)); assert(s.enqueue(57,6,x,true));
  assert(s.finish(57));
  unsigned newInferences=0;
  while(s.next()) { assert(s.submit(extra)); ++newInferences; }
  assert(newInferences==2); // previous five scores were cached
  assert(s.result().taps==7 && s.result().class_id==0);
  assert(s.result().agreement>0.85f); assert(!s.resume(57));
  // Seven taps must still abstain when only five of seven agree.
  s.begin(58);
  for(unsigned i=0;i<5;++i) assert(s.enqueue(58,i,x,true));
  assert(s.finish(58));
  for(int i=0;i<5;++i) assert(s.submit(i<3?strong:other));
  assert(s.result().class_id==-1); assert(s.resume(58));
  assert(s.enqueue(58,5,x,true)); assert(s.enqueue(58,6,x,true));
  assert(s.finish(58)); while(s.next()) assert(s.submit(strong));
  assert(s.result().taps==7 && s.result().class_id==-1);
  assert(!s.resume(58)); assert(!s.enqueue(58,7,x,true));
  // Empty and nonfinite model outputs must not consume a queued window.
  s.begin(59); assert(s.enqueue(59,1,x,true)); assert(s.finish(59));
  const float zero[3]={0,0,0};
  const float inf[3]={std::numeric_limits<float>::infinity(),0,0};
  const float negative[3]={-0.1f,0.8f,0.3f};
  assert(!s.submit(zero)); assert(!s.submit(inf)); assert(!s.submit(negative));
  assert(s.next()); assert(s.submit(strong)); assert(!s.next());
  s.begin(60); assert(s.finish(60)); s.fail();
  assert(s.result().state==FruitState::Uncertain);
  FloatFruitSession fs; float fx[800]{};
  fs.begin(70);
  for(unsigned i=0;i<5;++i) { fx[799]=float(i)+0.125f; assert(fs.enqueue(70,i,fx,true)); }
  fx[799]=-999; assert(fs.finish(70));
  for(unsigned i=0;i<5;++i) { assert(fs.next()[799]==float(i)+0.125f); assert(fs.submit(strong)); }
  assert(fs.result().class_id==0 && fs.result().taps==5);
  static_assert(FloatFruitSession::kFeatureBytes==3200,"Float input must stay float32");
  std::puts("fruit_session state/ownership/invalid/overflow/reset/consensus tests passed");
}
