#include "stories.h"
#include <cassert>
#include <cstdio>
static tiny::Cache cache;
int main(int argc,char **argv) {
  tiny::Context context{};
  context.cache=&cache;
  assert(!context.encode("") && !context.encode("a\n"));
  assert(!context.encode("12345678901234567890123456789012345678901234567890123456789012345"));
  for(int i=1;i<argc;i++) {
    fputs(argv[i],stdout);
    int n=context.generate(argv[i],[](const char *s){fputs(s,stdout);return true;},[]{});
    assert(n>0 && n<=tiny::MaxOutput);
    puts("");
  }
}
