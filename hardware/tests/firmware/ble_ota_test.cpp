#include "ble_ota_buffer.h"
#include <cassert>
#include <cstdio>
using namespace coco_update;
int main(){
  Buffer tx;
  uint8_t h[128]={},data[20]={},app[40]={};
  data[0]=0xe9;
  assert(!tx.put(3,1,h,4,0));
  assert(tx.put(3,0,h,32,0));
  assert(!tx.put(2,32,h,96,1));
  assert(!tx.put(3,32,h,97,1));
  assert(tx.put(3,32,h,96,2) && tx.state==Check);
  assert(!tx.put(3,128,data,20,2));
  tx.accept(app,40,2);
  assert(!tx.put(2,128,data,20,3));
  assert(tx.put(3,128,data,20,3));
  assert(!tx.put(3,128,data,20,4));
  assert(!tx.put(3,149,data,19,4));
  assert(!tx.put(3,148,data,21,4));
  assert(tx.put(3,148,data,20,4) && tx.state==Complete);
  assert(!tx.put(3,0,h,128,5) && tx.received==168);
  assert(!tx.expired(80000));
  tx.reset(2);
  assert(tx.received==0 && !tx.app && tx.error==2);
  assert(tx.put(7,0,h,16,0xfffffff0U));
  assert(!tx.expired(50) && tx.expired(31000));
  tx.reset(0);
  assert(tx.put(7,0,h,128,0) && tx.state==Check);
  tx.accept(app,40,1);
  assert(tx.expired(31000));
  tx.reset(0);
  for(unsigned i=0;i<128;i+=16) assert(tx.put(3,i,h+i,16,i));
  tx.accept(app,40,10);
  assert(tx.put(3,128,data,20,11));
  assert(!tx.detach(3) && tx.owner==0xffff);
  assert(!tx.reclaim(4,0,data,16,12) && tx.owner==0xffff);
  for(unsigned i=0;i<128;i+=16) assert(tx.reclaim(4,i,h+i,16,12+i));
  assert(tx.owner==4 && tx.received==148);
  assert(tx.put(4,148,data,20,22) && tx.state==Complete);
  tx.reset(0);
  assert(tx.put(3,0,h,128,0));
  tx.accept(app,40,0);
  assert(!tx.detach(3));
  assert(!tx.reclaim(4,0,h,128,30001));
  puts("PASS");
}
