#pragma once
#include "stories.h"
namespace tiny {
extern const float viWeights[260032];
extern const char *const viWords[512];
extern const int viStart,viEnd;
constexpr size_t WireLimit=160;

// Normalize Vietnamese diacritics for the prompt vocabulary only.
inline char fold(const unsigned char *&p) {
  unsigned char c=*p++;
  if(c<128) {
    if(c>='A' && c<='Z') return c-'A'+'a';
    if((c>='a' && c<='z') || (c>='0' && c<='9') || c=='+') return char(c);
    return ' ';
  }
  char unit[5]={char(c),0,0,0,0};
  for(unsigned i=1;i<4 && (*p&0xc0)==0x80;++i) unit[i]=char(*p++);
  if(c==0xcc || c==0xcd) return 0;
  const char *variants[]={
    "àáạảãâầấậẩẫăằắặẳẵÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴ",
    "èéẹẻẽêềếệểễÈÉẸẺẼÊỀẾỆỂỄ","ìíịỉĩÌÍỊỈĨ",
    "òóọỏõôồốộổỗơờớợởỡÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠ",
    "ùúụủũưừứựửữÙÚỤỦŨƯỪỨỰỬỮ","ỳýỵỷỹỲÝỴỶỸ","đĐ"};
  for(int i=0;i<7;i++) if(strstr(variants[i],unit)) return "aeiouyd"[i];
  return ' ';
}

inline bool encodeVi(Context& ctx,const char *input) {
  auto p=reinterpret_cast<const unsigned char*>(input);
  ctx.length=1;ctx.tokens[0]=1;
  int unknown=0;
  while(*p) {
    char word[32];int n=0;
    while(*p) {
      if(*p=='+' && n) break;
      char c=fold(p);
      if(!c) continue;
      if(c==' ') break;
      if(n>=31) return false;
      word[n++]=c;
      if(c=='+') break;
    }
    if(!n) continue;
    if(ctx.length>18) return false;
    word[n]=0;
    int id=4;
    for(int j=5;j<viStart;j++) if(!strcmp(viWords[j],word)){id=j;break;}
    ctx.tokens[ctx.length++]=id;
    if(id==4) ++unknown;
  }
  if(ctx.length==1 || 2*unknown>ctx.length-1) {
    ctx.tokens[1]=4;ctx.length=2;
  }
  ctx.tokens[ctx.length++]=3;
  return true;
}

// Causal generation, no table of responses or intent-to-answer mapping.
template<class Sink,class Yield>
int chat(Context& ctx,const char *input,Sink send,Yield pause) {
  if(!ctx.cache || !encodeVi(ctx,input)) return -1;
  int n=0,token=1;
  for(int pos=0;pos<40;pos++) {
    bool predict=pos+1>=ctx.length;
    int next=ctx.step(token,pos,predict,viWeights);
    pause();
    if(!predict){token=ctx.tokens[pos+1];continue;}
    if(next==2) break;
    if(next<viStart || next>=viEnd) return -1;
    const char *word=viWords[next];
    char piece[48];
    int len=snprintf(piece,sizeof piece,"%s%s",n && !strchr(".,?!",word[0])?" ":"",word);
    if(len<=0 || size_t(len)>=sizeof piece || !send(piece)) return -2;
    token=next;++n;
  }
  return n;
}
}
