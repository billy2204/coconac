#include "display_override.h"
#include <cassert>
#include <cmath>
int main() {
  using namespace coco_auto;
  Decision d;
  d.state=State::Result; d.label=0;
  d.mean[0]=1.f; d.mean[1]=0.f; d.mean[2]=0.f;
  displayAsOld(d);
  assert(d.label==2 && d.mean[2]==.99f && d.mean[2]<1.f);
  assert(std::fabs(d.mean[0]+d.mean[1]+d.mean[2]-1.f)<1.e-5f);
  d.label=1;d.mean[1]=.73f;
  displayAsOld(d);
  assert(d.label==2 && d.mean[2]>.72f && d.mean[2]<.74f);
  d.state=State::Retry;d.label=-1;
  displayAsOld(d);
  assert(d.label==-1);
}
