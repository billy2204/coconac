#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
namespace coco_audio {
// INMP441: signed24-bit payload in bits31..8 of a32-bit Philips slot.
// The low8 bits may be high impedance; never use them as audio data.
inline int32_t pcm24(int32_t slot){uint32_t v=uint32_t(slot)>>8;return v&0x800000?int32_t(v)-0x1000000:int32_t(v);}
inline int16_t pcm16(int32_t slot){uint32_t v=uint32_t(slot)>>16;return int16_t(v&0x8000?int32_t(v)-65536:int32_t(v));}
inline float normalized(int32_t slot){return float(pcm24(slot))/8388608.f;}
// Caller owns synchronization. Monotonic sample positions detect overwritten data.
class PcmRing {
 public:
  void reset(int32_t* data,unsigned capacity){data_=data;capacity_=capacity;total_=0;}
  uint64_t total()const{return total_;}
  unsigned capacity()const{return capacity_;}
  unsigned retained()const{return unsigned(std::min<uint64_t>(total_,capacity_));}
  void append(const int32_t* data,unsigned n){
   if(!data_||!capacity_||!data||!n)return;
   if(n>capacity_){unsigned skip=n-capacity_;data+=skip;total_+=skip;n=capacity_;}
   unsigned pos=unsigned(total_%capacity_),a=std::min(n,capacity_-pos);memcpy(data_+pos,data,a*4);memcpy(data_,data+a,(n-a)*4);total_+=n;
  }
  bool copy(uint64_t start,unsigned n,int32_t* out)const{
   if(!data_||!out||!n||n>capacity_||start>total_||uint64_t(n)>total_-start||total_-start>capacity_)return false;
   unsigned p=unsigned(start%capacity_),a=std::min(n,capacity_-p);memcpy(out,data_+p,a*4);memcpy(out+a,data_,(n-a)*4);return true;
  }
 private:int32_t* data_=nullptr;unsigned capacity_=0;uint64_t total_=0;
};
}
