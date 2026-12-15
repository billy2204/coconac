#pragma once
#include <cstdlib>
#include <initializer_list>
#include "stories_vi.h"
#include "kb_digest.h"

namespace kb {
static constexpr const char* sources[] = {
 "uit-lich-su-thanh-lap","vih-exhibition","vnu-directory",
 "vnu-faculty","vnu-hub","vnu-overview","vnu-verified"};
static const uint8_t *indexData=nullptr;
static uint64_t lastClient=0;
static uint32_t lastScope=0;
#ifdef ARDUINO
// Tail of pcmdata. The 54 PCM fixtures end below 0xd9b000.
static bool mount() {
  auto p=esp_partition_find_first(ESP_PARTITION_TYPE_DATA,
      static_cast<esp_partition_subtype_t>(0x40),"pcmdata");
  if(!p || p->address!=0x810000 || p->size<0x590000+kbSize) return false;
  auto b=(uint8_t*)heap_caps_malloc(kbSize,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  if(!b) return false;
  unsigned char digest[32];
  if(esp_partition_read(p,0x590000,b,kbSize)!=ESP_OK ||
     mbedtls_sha256(b,kbSize,digest,0) || memcmp(digest,kbHash,32)) {
    heap_caps_free(b);return false;
  }
  indexData=b;return true;
}
#endif

struct Row {
  uint32_t scope;
  uint16_t segment;
  uint8_t doc,rank;
  uint16_t count,bytes;
};
static_assert(sizeof(Row)==12,"index layout");
struct Hit {
  uint32_t scope=0;
  uint16_t segment=0;
  uint8_t doc=0;
  char text[824]={};
};
static uint32_t key(const char* s) {
  uint32_t h=2166136261u;
  while(*s) h=(h^uint8_t(*s++))*16777619u;
  return h;
}
static void normalize(const char* in,char* buf,size_t cap) {
  const auto* p=(const unsigned char*)in;
  size_t n=1; buf[0]=' ';
  while(*p && n+2<cap) {
    char c=tiny::fold(p);
    if(!c || (c==' ' && buf[n-1]==' ')) continue;
    buf[n++]=c;
  }
  if(buf[n-1]!=' ') buf[n++]=' ';
  buf[n]=0;
}
static bool removePhrase(char* s,const char* phrase) {
  char* p=strstr(s,phrase);
  if(!p) return false;
  memmove(p,p+strlen(phrase)-1,strlen(p+strlen(phrase)-1)+1);
  return true;
}
struct Alias {const char *phrase,*name;};
static const Alias aliases[]={
 {" trung tam doi moi sang tao ","vih"},{" innovation hub ","vih"},{" vih ","vih"},
 {" truong dai hoc cong nghe thong tin ","uit"},{" dai hoc cong nghe thong tin ","uit"},
 {" truong cong nghe thong tin ","uit"},{" uit ","uit"},{" qsc ","uit"},
 {" bach khoa ","hcmut"},{" hcmut ","hcmut"},{" khoa hoc tu nhien ","hcmus"},
 {" hcmus ","hcmus"},{" hcmussh ","hcmussh"},{" kinh te luat ","uel"},
 {" uel ","uel"},{" hcmiu ","hcmiu"},{" agu ","agu"},{" uhs ","uhs"},
 {" dai hoc quoc gia ","vnu"},{" dhqg ","vnu"},{" vnu ","vnu"},{" vnuhcm ","vnu"},
 {" dhqghcm ","vnu"}};
enum Mode {Chat,Found,Missing,Unavailable};
static Mode search(const char* question,uint64_t client,bool force,Hit &hit) {
  char buf[220];normalize(question,buf,sizeof buf);
  uint32_t scope=0;
  bool project=false;
  if(char* id=strstr(buf," vih ")) {
    long num=strtol(id+5,nullptr,10);
    if(num>24 && num<100) return Missing;
    if(num>=1 && num<=24) {
      char tag[14];snprintf(tag,sizeof tag,"vih%02d",int(num));
      scope=key(tag);project=true;
    }
  }
  for(auto &a:aliases) if(removePhrase(buf,a.phrase) && !scope) scope=key(a.name);
  if(scope) {
    removePhrase(buf," thanh pho ho chi minh ");
    removePhrase(buf," tp ho chi minh ");
    removePhrase(buf," ho chi minh ");
    removePhrase(buf," tp hcm ");
    removePhrase(buf," hcm ");
    removePhrase(buf," tphcm ");
  }
  removePhrase(buf," du an ");
  bool where=removePhrase(buf," vi tri ")||removePhrase(buf," o dau ")||removePhrase(buf," nam dau ");
  bool howMany=removePhrase(buf," bao nhieu ");
  bool follow=where||howMany;
  for(const char *s:{" thanh lap "," khau hieu "," giam doc "," hieu truong ",
        " tien than "," ngay nao "," nam nao "," dia chi "," tru so "," ra mat ",
        " suc chua "," khi nao "," ten tieng anh "," ma truong "," quyet dinh ",
        " kinh phi "," hoi truong "," khoi cong "," cat noc "," thuoc "," con "})
    if(strstr(buf,s)) follow=true;
  if(!scope && client && client==lastClient && follow &&
     !strstr(buf," ban ") && !strstr(buf," toi ") && !strstr(buf," minh ")) scope=lastScope;
  if(scope) removePhrase(buf," truong dai hoc ");
  for(const char *s:{" hien nay "," hien tai "," bay gio "," cho minh hoi "," cho toi hoi ",
      " la ai "," khi nao "," nam nao "," ngay nao "," bao gio "," luc nao "," nao vay ",
      " thong tin ve "," hay cho biet "," ban co the "," truong nay "," trung tam nay "})
    removePhrase(buf,s);
  uint32_t q[24];int n=0;
  bool specific=false;
  const char* stop=" ban biet ve gi la cua co the cho hoi hay toi minh voi duoc vay nhe a nao o ai bao gio ngay khi nam may the nao con va tai nay mot it nhu sao khong noi them em giup cho ";
  char *rest=nullptr;
  for(char* w=strtok_r(buf," ",&rest);w && n<20;w=strtok_r(nullptr," ",&rest)) {
    char part[224];snprintf(part,sizeof part," %s ",w);
    if((strstr(stop,part) && !(howMany && !strcmp(w,"cho")) && !(!strcmp(w,"hoi") && rest && !strncmp(rest,"truong ",7))) || (!strcmp(w,"truong") && !(n && (q[n-1]==key("hoi") || q[n-1]==key("hieu") || q[n-1]==key("ma"))))) continue;
    if(!strcmp(w,"reachy") || !strcmp(w,"cruzr") || !strcmp(w,"mbci") || !strcmp(w,"wormage") || !strcmp(w,"k9")) specific=true;
    q[n++]=key(w);
  }
  if(where && n==0){q[n++]=key("dia");q[n++]=key("chi");}
  if(howMany && n==0){q[n++]=key("quy");q[n++]=key("mo");}
  if(scope && follow && !n && !where && !howMany){q[n++]=key("thanh");q[n++]=key("lap");}
  if(!n && scope){q[n++]=key("gioi");q[n++]=key("thieu");}
  bool requested=scope||force||specific;
  if(!indexData) return requested?Unavailable:Chat;
  if(n<2 && !requested) return Chat;
  if(!n) return Missing;
  int best=-10000;
  uint32_t pos=0;
  while(pos<kbSize) {
    Row row;
    if(kbSize-pos<sizeof row) return Unavailable;
    memcpy(&row,indexData+pos,sizeof row);pos+=sizeof row;
    unsigned textPos=pos+4u*row.count;
    if(row.doc>=7 || row.bytes>=sizeof(hit.text) || textPos+row.bytes>kbSize) return Unavailable;
    auto ids=reinterpret_cast<const uint32_t*>(indexData+pos);
    pos=(textPos+row.bytes+3u)&~3u;
    if(scope && row.scope!=scope) continue;
    int matched=0,pairs=0,first=10000;
    for(int j=0;j<n;j++) {
      bool yes=false,adj=false;
      for(int i=0;i<row.count;i++) if(ids[i]==q[j]) {
        yes=true;
        if(i<first) first=i;
        if(j && i && ids[i-1]==q[j-1]) adj=true;
      }
      matched+=yes;pairs+=adj;
    }
    if(!project) {
      if(!matched || 4*matched<3*n || (n<=3 && matched<n)) continue;
      if(!scope && n>=2 && !pairs)continue;
      if(!requested && (matched<n || !pairs || q[0]==key("ten")))continue;
    }
    int score=matched*100+pairs*45+row.rank*6-(first<20?first:20)-row.count/8;
    if(score>best) {
      best=score;
      hit.scope=row.scope;hit.doc=row.doc;hit.segment=row.segment;
      memcpy(hit.text,indexData+textPos,row.bytes);hit.text[row.bytes]=0;
    }
  }
  return hit.scope ? Found : (requested?Missing:Chat);
}

// The model reads the question and evidence prefix, then predicts a copy
// action. The quoted bytes never pass through its small output vocabulary.
static int token(const char *s) {
  for(int j=5;j<tiny::viStart;j++) if(!strcmp(tiny::viWords[j],s))return j;
  return 4;
}
static void prefix(tiny::Context& c,const char* text) {
  char buf[220];normalize(text,buf,sizeof buf);
  char *rest=nullptr;int n=0;
  for(char* w=strtok_r(buf," ",&rest);w && n<10;w=strtok_r(nullptr," ",&rest)) {
    int id=token(w);
    if(id!=4){c.tokens[c.length++]=id;++n;}
  }
  if(!n)c.tokens[c.length++]=4;
}
template<class Yield>
bool read(tiny::Context& c,const char* question,const Hit& hit,char* answer,size_t cap,int& generated,Yield pause) {
  c.clear();c.length=0;
  c.tokens[c.length++]=1;
  c.tokens[c.length++]=token("kbask");
  prefix(c,question);
  if(hit.scope){c.tokens[c.length++]=token("kbpass");prefix(c,hit.text);}
  c.tokens[c.length++]=token(hit.scope?"kbhit":"kbmiss");
  c.tokens[c.length++]=3;
  generated=0;
  size_t written=0;
  for(int i=0;i<c.length+16;i++) {
    bool predict=i>=c.length-1;
    int id=c.step(c.tokens[i],i,predict);pause();
    if(!predict)continue;
    if(id==2)return !hit.scope && generated>0;
    if(id<tiny::viStart || id>=tiny::viEnd)return false;
    const char* word=tiny::viWords[id];
    if(!strcmp(word,"<cite>"))return hit.scope!=0;
    int len=snprintf(answer+written,cap-written,"%s%s",written && !strchr(".,?!",word[0])?" ":"",word);
    if(len<0 || size_t(len)>=cap-written)return false;
    written+=len;
    c.tokens[c.length+generated++]=id;
  }
  return false;
}
}
