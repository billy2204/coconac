#include "tap_gate.h"
#include <cassert>
#include <limits>
#include <cstdio>

int main() {
  float x[3200]={};
  for(unsigned j=160;j<240;++j)x[j]=.3f;
  using namespace coco_live;
  assert(acceptAutoTap(0.f,x,.05f));  // original route
  assert(acceptAutoTap(-1.8f,x,.005f));
  assert(!acceptAutoTap(-2.3f,x,.005f));
  assert(!acceptAutoTap(-1.8f,x,.02f));  // weak relative to background
  assert(!acceptAutoTap(-1.8f,x,0.f));
  assert(!acceptAutoTap(std::numeric_limits<float>::quiet_NaN(),x,.005f));
  // A loud spike alone and a tone without decay must not open the extra path.
  float f[800];
  std::fill_n(f,800,-13.f);
  assert(!acceptAutoTap(-3.9f,x,.005f,f));
  for(int t=0;t<7;++t) f[5*20+t]=3.f;
  assert(!acceptAutoTap(-3.9f,x,.005f,f));
  for(int t=3;t<7;++t) f[5*20+t]=0.f;
  assert(acceptAutoTap(-3.9f,x,.005f,f));
  assert(!acceptAutoTap(-4.1f,x,.005f,f,kGate1803));
  assert(acceptAutoTap(-5.1f,x,.005f,f));
  assert(!acceptAutoTap(-6.1f,x,.005f,f));
  // A weaker resonance can now pass, but an almost absent one stays blocked.
  f[5*20]=5.f;
  for(int t=3;t<7;++t) f[19*20+t]=std::log(4.f);
  assert(!acceptAutoTap(-3.f,x,.005f,f,kGate1803));
  assert(acceptAutoTap(-3.f,x,.005f,f));
  for(int t=3;t<7;++t) f[19*20+t]=std::log(12.f);
  assert(!acceptAutoTap(-3.f,x,.005f,f));
  assert(!acceptAutoTap(-3.9f,x,.012f,f));
  f[5*20+4]=NAN;
  assert(!acceptAutoTap(-3.9f,x,.005f,f));
  for(unsigned j=1600;j<3200;++j)x[j]=.1f;
  assert(!acceptAutoTap(-1.8f,x,.005f));  // sustained
  assert(!passSpectrum(nullptr));
  puts("PASS");
}
