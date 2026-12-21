#pragma once
#include <stdint.h>

namespace recovery {
constexpr uint32_t kWindowMs=30000;
constexpr uint8_t kFailureLimit=3;
inline uint8_t consecutive(uint64_t previous,uint32_t build,bool crashed) {
  if(!crashed || (previous >> 8)!=build) return 0;
  const uint8_t count=uint8_t(previous);
  return count>=kFailureLimit?kFailureLimit:uint8_t(count+1);
}
inline uint64_t marker(uint32_t build,uint8_t count) {
  return (uint64_t(build)<<8)|count;
}
struct Confirmation {
  bool armed=false, pressed=false;
  uint32_t started=0, down=0;
  void arm(uint32_t now){armed=true;pressed=false;started=now;}
  bool poll(uint32_t now,bool button,bool allowed) {
    if(!armed) return false;
    if(!allowed || now-started>=20000) {armed=false;return false;}
    if(button && !pressed) {down=now;pressed=true;}
    if(button || !pressed) return false;
    armed=false;
    return now-down>=60 && now-down<1800;
  }
};
}
