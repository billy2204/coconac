#pragma once
#include <cstdint>
#include <cstring>
#include <algorithm>

namespace coco_update {
inline bool newerImage(const uint8_t* app,size_t size,uint32_t running) {
  const char prefix[]="COCO-S3-OTA:";
  auto* end=app+size;
  for(auto* p=app;p<end;) {
    p=std::search(p,end,prefix,prefix+sizeof(prefix)-1);
    if(p==end) break;
    p+=sizeof(prefix)-1;
    uint64_t number=0;
    unsigned digits=0;
    while(p<end && *p>='0' && *p<='9' && digits<10) {
      number=number*10+(*p++-'0');
      ++digits;
    }
    if(p<end && !*p && digits==10 && number<=UINT32_MAX && number>running) return true;
  }
  return false;
}

enum Phase : uint8_t { Idle, Header, Check, Receive, Complete, Flash, Reboot };
struct Buffer {
  uint8_t header[128]={}, *app=nullptr;
  uint32_t received=0, total=0, touched=0;
  uint16_t owner=0xffff;
  Phase state=Idle;
  bool smp=false, local=false;
  uint8_t error=0;
  uint16_t claiming=0xffff, matched=0;

  // A disconnected signed sender can reclaim staged bytes for 30 s.
  // Reassemble the exact same signed envelope, including small MTU writes.
  bool detach(uint16_t conn) {
    if(claiming==conn) { claiming=0xffff; matched=0; }
    if(owner!=conn || state>=Complete) return false;
    if(state==Receive && !local) { owner=0xffff;return false; }
    return true;
  }
  bool reclaim(uint16_t conn,uint32_t off,const uint8_t* data,uint32_t size,uint32_t now) {
    if(state!=Receive || owner!=0xffff || smp || local || expired(now) ||
       !data || !size || off>=128 || size>128-off) return false;
    if(!off) {claiming=conn;matched=0;}
    if(claiming!=conn || off!=matched || memcmp(header+off,data,size)) return false;
    matched+=size;
    if(matched==128) {owner=conn;claiming=0xffff;matched=0;touched=now;}
    return true;
  }

  void reset(uint8_t reason) {
    *this=Buffer{};
    error=reason;
  }
  bool expired(uint32_t now) const {
    return (state==Header || state==Receive) && uint32_t(now-touched)>=30000;
  }
  void accept(uint8_t* dst,uint32_t bytes,uint32_t now) {
    app=dst;
    total=bytes+128;
    touched=now;
    state=Receive;
  }
  // Offsets include the signed header. Gaps and duplicates leave the ACK unchanged.
  bool put(uint16_t conn,uint32_t offset,const uint8_t* p,uint32_t size,uint32_t now) {
    if(!size || !p || offset!=received) return false;
    if(state==Idle && size<=128) {
      state=Header;
      owner=conn;
      error=0;
    }
    if(owner!=conn) return false;
    if(state==Header && size<=128-received) {
      memcpy(header+received,p,size);
      if(received+size==128) state=Check;
    } else if(state==Receive && size<=total-received) {
      memcpy(app+(received-128),p,size);
      if(received+size==total) state=Complete;
    } else return false;
    received+=size;
    touched=now;
    return true;
  }
};
}
