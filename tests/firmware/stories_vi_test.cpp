#include <cstdio>
#include "stories_vi.h"
static tiny::Cache cache;
int main(int argc,char**argv) {
   tiny::Context ctx{};
   ctx.cache=&cache;
   for(int i=1;i<argc;i++) {
      printf("%s\t",argv[i]);
      int n=tiny::chat(ctx,argv[i],[](const char* p){fputs(p,stdout);return true;},[]{});
      if(n<=0) printf("[error %d]",n);
      puts("");
   }
}
