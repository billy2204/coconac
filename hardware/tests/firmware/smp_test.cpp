#include "smp_codec.h"
#include "ble_ota_buffer.h"
#include <cassert>
#include <cstdio>
#include <vector>
using namespace coco_smp;
int main() {
  uint8_t req[]={2,0,0,0,0,1,44,1};
  uint8_t auth[128]={},app[32]={0xe9};
  Reply packet(req);
  packet.data[0]=2;
  packet.byte(0xa4);
  packet.text("off"); packet.number(0);
  packet.text("data"); packet.bytes(app,sizeof app);
  packet.text("auth"); packet.bytes(auth,sizeof auth);
  packet.text("len"); packet.number(1000000);
  auto len=packet.finish();
  assert(len);
  Upload u;
  for(size_t n=0;n<len-8;n++) assert(!u.decode(packet.data+8,n));
  for(size_t split=1;split<len;split++) {
    Stream s;
    int calls=0;
    auto check=[&](const uint8_t* p,size_t n) {
      assert(n==len && u.decode(p+8,n-8) && u.size==32 && u.data[0]==0xe9);
      assert(u.total==1000000 && u.auth && u.off==0);
      ++calls;
    };
    s.feed(packet.data,split,check);
    assert(!calls);
    s.feed(packet.data+split,len-split,check);
    assert(calls==1);
    std::vector<uint8_t> two(packet.data,packet.data+len);
    two.insert(two.end(),packet.data,packet.data+len);
    s.feed(two.data(),two.size(),check);
    assert(calls==3);
    uint8_t huge[]={2,0,255,255,0,1,0,1};
    s.feed(huge,sizeof huge,check);
    assert(!s.used && calls==3);
  }
  uint8_t duplicate[]={0xa2,0x63,'o','f','f',1,0x63,'o','f','f',2};
  assert(!u.decode(duplicate,sizeof duplicate));
  uint8_t probe[]={0xbf,0x63,'o','f','f',1,0xff};
  assert(u.decode(probe,sizeof probe) && !u.size && u.off==1);
  uint8_t invalid[]={0xa1,0x63,'o','f','f',0};
  assert(!u.decode(invalid,sizeof invalid));
  Reply r(req);
  r.result(0,1000000);
  assert(r.finish()==22 && r.data[0]==3 && r.data[6]==44 && r.data[3]==14);
  const uint8_t marker[]="COCO-S3-OTA:\0COCO-S3-OTA:2026122102";
  assert(coco_update::newerImage(marker,sizeof marker,2026122101));
  assert(!coco_update::newerImage(marker,sizeof marker,2026122102));
  assert(!coco_update::newerImage(marker,sizeof marker-1,2026122101));
  puts("PASS");
}
