#include "stories_vi.h"
#include <cassert>
static tiny::Cache cache;
static float weights[tiny::N];
int main(int argc,char**argv) {
   tiny::Context ctx{};
   ctx.cache=&cache; ctx.model=weights;
   assert(ctx.load());
   unsigned id=1;
   for(int i=1;i<argc;i++) {
      if(!strcmp(argv[i],"--")) {++id;continue;}
      if(!strcmp(argv[i],"--cold")) {ctx.reused=0;continue;}
      printf("%s\t",argv[i]);
      int n=tiny::chat(ctx,id,argv[i],[](const char* p){fputs(p,stdout);return true;},[]{});
      if(n<=0) printf("[error %d]",n);
      puts("");
   }
}
