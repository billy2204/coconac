#include "recovery_policy.h"
#include <cassert>
#include <cstdio>
int main(){
  using namespace recovery;
  assert(consecutive(0,2026122108,true)==0);
  assert(consecutive(marker(2026122108,0),2026122108,true)==1);
  assert(consecutive(marker(2026122108,2),2026122108,true)==3);
  assert(consecutive(marker(2026122108,3),2026122108,true)==3);
  assert(consecutive(marker(2026122108,2),2026122109,true)==0);
  assert(consecutive(marker(2026122108,2),2026122108,false)==0);
  Confirmation c;
  c.arm(100);
  assert(!c.poll(110,false,true));
  assert(!c.poll(120,true,true));
  assert(c.poll(210,false,true));
  assert(!c.poll(220,false,true));
  c.arm(100);
  assert(!c.poll(20100,false,true));
  puts("PASS");
}
