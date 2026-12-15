#include <cstdio>
#include <cstdlib>
#include <initializer_list>
#include <cassert>
#include "knowledge.h"
static tiny::Cache cache;
static float model[tiny::N];
static uint8_t data[kbSize];
int main(int argc,char **argv) {
  tiny::Context c{};
  c.cache=&cache;c.model=model;assert(c.load());
  FILE *fp=fopen(argv[1],"rb");
  assert(fp && fread(data,1,kbSize,fp)==kbSize);fclose(fp);
  kb::indexData=data;
  for(int i=2;i<argc;i++) {
    if(!strcmp(argv[i],"--")) {kb::lastClient=0;continue;}
    kb::Hit h;
    const char *q=argv[i];bool force=*q=='?';if(force)q++;
    auto mode=kb::search(q,22,force,h);
    printf("%s\t",q);
    kb::lastClient=0;
    if(mode==kb::Chat){puts("chat");continue;}
    assert(mode!=kb::Unavailable);
    char out[200]={};int tokens;
    bool ok=kb::read(c,q,h,out,sizeof(out),tokens,[]{});
    if(h.scope){kb::lastClient=22;kb::lastScope=h.scope;}
    printf("%s\t%s\t%d\t%s\t%s\n",ok?"ok":"bad",h.scope?kb::sources[h.doc]:"miss",h.segment,out,h.text);
  }
}
