#pragma once
#include <cstdint>
#include <cstring>
#include <algorithm>

// SMP v1, image group. Limit request memory independently of the peer's MTU.
namespace coco_smp {
struct Stream {
  uint8_t frame[1100];
  size_t used=0;
  template<class Handler>
  void feed(const uint8_t* p,size_t n,Handler dispatch) {
    while(n) {
      const size_t end=used<8?8:8+256*frame[2]+frame[3];
      if(end>sizeof frame) { used=0; return; }
      const size_t take=std::min(n,end-used);
      memcpy(frame+used,p,take);
      used+=take; p+=take; n-=take;
      if(used>=8) {
        const size_t size=8+256*frame[2]+frame[3];
        if(size>sizeof frame) { used=0; return; }
        if(used==size) { used=0; dispatch(frame,size); }
      }
    }
  }
};

// Only definite-length strings and 32-bit unsigned values are needed here.
// Reject duplicate fields, nested objects and trailing or incomplete data.
struct Reader {
  const uint8_t *p,*end;
  bool number(unsigned type,uint32_t& x) {
    if(p==end || (*p>>5)!=type) return false;
    x=*p++&31;
    if(x<24) return true;
    if(x>26) return false;
    unsigned n=1u<<(x-24);
    if(size_t(end-p)<n) return false;
    x=0;
    while(n--) x=(x<<8)|*p++;
    return true;
  }
  bool bytes(unsigned type,const uint8_t*& v,uint32_t& n) {
    if(!number(type,n) || n>size_t(end-p)) return false;
    v=p; p+=n; return true;
  }
};
struct Upload {
  uint32_t off=0,total=0,size=0;
  const uint8_t *data=nullptr,*auth=nullptr;
  bool decode(const uint8_t* p,size_t n) {
    *this=Upload{};
    if(!n) return false;
    Reader r{p,p+n};
    const bool indefinite=*p==0xbf;
    uint32_t fields=8;
    if(indefinite) ++r.p;
    else if(!r.number(5,fields) || fields>8) return false;
    unsigned seen=0;
    for(unsigned i=0;i<fields;++i) {
      if(indefinite && r.p!=r.end && *r.p==0xff) break;
      uint32_t len,value;
      const uint8_t* key;
      if(!r.bytes(3,key,len)) return false;
      auto is=[&](const char* s){return strlen(s)==len && !memcmp(key,s,len);};
      unsigned bit=0;
      if(is("off")) { bit=1; if(!r.number(0,off)) return false; }
      else if(is("len")) { bit=2; if(!r.number(0,total) || !total) return false; }
      else if(is("data")) { bit=4; if(!r.bytes(2,data,size)) return false; }
      else if(is("image")) { bit=8; if(!r.number(0,value) || value) return false; }
      else if(is("auth")) {
        bit=64;
        if(!r.bytes(2,auth,value) || value!=128) return false;
      }
      else if(is("sha")) {
        bit=16;
        const uint8_t* sha;
        if(!r.bytes(2,sha,value) || value!=32) return false;
      } else if(is("upgrade")) {
        bit=32;
        if(r.p==r.end || (*r.p!=0xf4 && *r.p!=0xf5)) return false;
        ++r.p;
      } else return false;
      if(seen&bit) return false;
      seen|=bit;
    }
    if(indefinite && (r.p==r.end || *r.p++!=0xff)) return false;
    return r.p==r.end && (seen&1) && (off || (total && size));
  }
};
struct Reply {
  uint8_t data[256]={};
  size_t used=8;
  bool ok=true;
  explicit Reply(const uint8_t* request) {
    memcpy(data,request,8);
    data[0]++; data[1]=0;
  }
  void byte(uint8_t b) {
    if(used<sizeof data) data[used++]=b;
    else ok=false;
  }
  void number(uint32_t x,unsigned prefix=0) {
    if(x<24) { byte(prefix+x); return; }
    unsigned n=x<256?1:x<65536?2:4;
    byte(prefix+(n==1?24:n==2?25:26));
    while(n) byte(x>>(8*--n));
  }
  void bytes(const uint8_t* p,size_t n,unsigned prefix=0x40) {
    number(n,prefix);
    while(n--) byte(*p++);
  }
  void text(const char* s) { bytes((const uint8_t*)s,strlen(s),0x60); }
  void flag(const char* key,bool b) { text(key); byte(b?0xf5:0xf4); }
  void result(unsigned rc,uint32_t offset=0) {
    byte(rc?0xa1:0xa2); text("rc"); number(rc);
    if(!rc) { text("off"); number(offset); }
  }
  void state(uint8_t slot,const char* version,const uint8_t* digest,bool confirmed) {
    byte(0xa2); text("images"); byte(0x81); byte(0xa8);
    text("slot"); number(slot);
    text("version"); text(version);
    text("hash"); bytes(digest,32);
    flag("bootable",true); flag("active",true); flag("confirmed",confirmed);
    flag("pending",false); flag("permanent",false);
    text("splitStatus"); number(0);
  }
  size_t finish() {
    data[2]=(used-8)>>8; data[3]=used-8;
    return ok?used:0;
  }
};
}
