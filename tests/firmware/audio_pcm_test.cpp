#include "../../firmware/esp32s3_resume/audio_pcm.h"
#include <cassert>
#include <cmath>
#include <cstdio>
using namespace coco_audio;
int main(){
 assert(pcm24(0x7fffff00)==8388607);assert(pcm24(int32_t(0x80000000))==-8388608);assert(pcm24(int32_t(0xffffff00))==-1);
 assert(pcm24(0x000000ff)==0);assert(pcm24(int32_t(0xffffffff))==-1);assert(pcm16(0x7fffffff)==32767);assert(pcm16(int32_t(0x80000000))==-32768);assert(pcm16(int32_t(0xffffffff))==-1);
 assert(normalized(int32_t(0x80000000))==-1.f);assert(normalized(0x7fffff00)<1.f);
 int32_t storage[8],x[16],out[8];for(int i=0;i<16;++i)x[i]=i;PcmRing r;r.reset(storage,8);r.append(x,6);assert(r.total()==6&&r.retained()==6&&r.copy(1,5,out));for(int i=0;i<5;++i)assert(out[i]==i+1);
 r.append(x+6,6);assert(r.total()==12&&r.retained()==8&&!r.copy(3,1,out));assert(r.copy(4,8,out));for(int i=0;i<8;++i)assert(out[i]==i+4);
 assert(!r.copy(12,1,out));assert(!r.copy(10,3,out));r.reset(storage,8);r.append(x,16);assert(r.total()==16&&r.copy(8,8,out));for(int i=0;i<8;++i)assert(out[i]==i+8);
 std::puts("audio PCM sign/alignment/range and ring wrap/retention/overrun tests passed");
}
