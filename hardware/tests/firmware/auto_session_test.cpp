#include "auto_session.h"
#include <cassert>
#include <cstdio>
using namespace coco_auto;
int main() {
  const float a[]={.98f,.01f,.01f}, b[]={.01f,.01f,.98f};
  float f[800];
  for(unsigned b=0;b<40;b++)
    for(unsigned t=0;t<20;t++) f[b*20+t]=kProfiles[0][b];
  assert(profileDistance(f)<1.e-6f);
  for(float &v:f)v=50.f;
  assert(profileDistance(f)>kMaxMse);
  f[1]=NAN;
  assert(!std::isfinite(profileDistance(f)));
  Session s;
  assert(s.id==1 && !s.count && s.target()==5);
  for(unsigned i=1;i<=4;i++){
    auto r=s.add(a,a,true,100*i);
    assert(r.state==State::Collect && s.count==i && s.id==1);
  }
  auto r=s.add(a,a,true,500);
  assert(r.state==State::Result && r.label==0 && s.count==5);
  s.finish(r,100000);
  assert(s.id==2 && !s.count && !s.eligible(147999) && s.eligible(148000));
  s.finish(r,101000); // A duplicate completion cannot advance the ID twice.
  assert(s.id==2 && !s.takeNextReady(147999));
  assert(s.takeNextReady(148000) && !s.takeNextReady(160000));
  for(unsigned i=1;i<=7;i++){
    r=s.add(a,b,true,5000+i);
    if(i==5 || i==6)assert(r.state==State::More && s.target()==7);
  }
  assert(r.state==State::Retry && r.label==-1);
  s.finish(r,200000);
  assert(s.id==2 && !s.count && !s.takeNextReady(248000));
  for(int i=0;i<7;i++)r=s.add(b,b,false,20000+i);
  assert(r.state==State::Retry && r.supported==0);
  s.finish(r,300000);
  for(int i=0;i<5;i++)r=s.add(b,b,i>=2,25000+i);
  assert(r.state==State::More && r.supported==3);
  r=s.add(b,b,true,26000);
  assert(r.state==State::More);
  r=s.add(b,b,true,27000);
  assert(r.label==2 && r.state==State::Result && r.supported==5);
  s.finish(r,400000);
  assert(s.id==3 && s.takeNextReady(448000));
  s.add(b,b,true,0xffffff00u);
  assert(!s.expire(9743,500000));
  assert(s.expire(9744,500000) && !s.count && s.id==3);
  assert(!s.eligible(499999));
  for(int i=0;i<5;i++)r=s.add(a,a,true,30000+i);
  assert(r.label==0 && r.mean[0]>.979f);
  Session reboot;
  assert(reboot.id==1 && !reboot.count && reboot.eligible(1));
  puts("PASS");
}
