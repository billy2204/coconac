#include "ble_display.h"
#include <cassert>
#include <cstring>
#include <climits>

int main() {
  using namespace coco_auto;
  Session fruit;
  const float young[]={.99f,.005f,.005f}, old[]={.005f,.005f,.99f};
  Decision d;
  for (unsigned i=1;i<=4;i++) {
    d=fruit.add(young,young,true,i);
    auto msg=coco_display::format(fruit,d);
    assert(!msg.finalResult && msg.text[3]=='0'+i && msg.text[5]=='5');
  }
  // The last tap alone disagrees with the session.
  d=fruit.add(old,old,true,5);
  auto m=coco_display::format(fruit,d);
  assert(m.finalResult && !strcmp(m.text,"#1 DUA NON") && d.mean[0]>.79f);
  fruit.finish(d,90000);
  assert(fruit.takeNextReady(138000));
  assert(!strcmp(coco_display::ready(fruit.id).text,"#2 READY"));
  assert(!strcmp(m.text,"#1 DUA NON"));
  for(unsigned i=1;i<=7;i++) {
    d=fruit.add(young,old,true,10+i);
    m=coco_display::format(fruit,d);
    assert(!m.finalResult);
    if(i==5) assert(!strcmp(m.text,"#2 5/7"));
    if(i==6) assert(!strcmp(m.text,"#2 6/7"));
  }
  assert(!strcmp(m.text,"#2 GO LAI"));
  fruit.finish(d,180000);
  assert(fruit.id==2);
  for(unsigned i=1;i<=7;i++) d=fruit.add(old,old,i>=3,20+i);
  m=coco_display::format(fruit,d);
  assert(m.finalResult && !strcmp(m.text,"#2 DUA GIA"));
  fruit.id=UINT_MAX;
  d.label=1;
  m=coco_display::format(fruit,d);
  assert(m.finalResult && !strcmp(m.text,"#4294967295 DUA VUA") && strlen(m.text)<=20);
  puts("PASS");
}
