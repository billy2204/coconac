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
  s.begin(60); assert(s.finish(60)); s.fail();
  assert(s.result().state==FruitState::Uncertain);
  std::puts("fruit_session state/ownership/invalid/overflow/reset/consensus tests passed");
}
