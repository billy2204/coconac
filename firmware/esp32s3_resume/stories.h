#pragma once
// CoCo conversational decoder. Grouped query attention and RoPE as in
// llama2.c (MIT, docs/tinyllamas-LICENSE.txt). No story model in this build.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
namespace tiny {
constexpr int D=128,F=352,H=16,K=64,L=6,V=1280,T=96;
constexpr int N=V*D+L*(2*D+2*D*D+2*K*D+3*D*F)+D;
static_assert(N==1271424,"check tensor layout");
extern const uint16_t packed[N];
extern const char* const viWords[V];
extern const int viStart,viEnd;
inline float unpack(uint16_t h) {
  unsigned e=(h>>10)&31, mant=h&1023;
  if(!e) return (h&0x8000?-1.f:1.f)*mant*0x1p-24f;
  uint32_t raw=(uint32_t(h&0x8000)<<16)|((e+112)<<23)|(mant<<13);
  float f; memcpy(&f,&raw,4);return f;
}
struct Cache {float key[L][T][K],value[L][T][K];};
struct Context {
  float x[D],z[D],a[D],q[D],gate[F],up[F],att[T];
  uint16_t tokens[T],previous[T];
  int length=0, prior=0, reused=0;
  uint64_t client=0;
  Cache* cache=nullptr;
  float* model=nullptr;
  void clear() {
    client=0; prior=reused=0;
    memset(previous,0,sizeof previous);
    memset(tokens,0,sizeof tokens);
  }
  bool load() {
    if(!model || !cache) return false;
    for(int i=0;i<N;i++) {
      if((packed[i]&0x7c00)==0x7c00) return false;
      model[i]=unpack(packed[i]);
    }
    return true;
  }
  static float dot(const float* a,const float* b,int n) {
    float result=0;
    for(int i=0;i<n;i+=4) {
      result+=a[i]*b[i];result+=a[i+1]*b[i+1];
      result+=a[i+2]*b[i+2];result+=a[i+3]*b[i+3];
    }
    return result;
  }
  static void linear(float *out,const float *matrix,const float *input,int rows,int cols) {
    for(int r=0;r<rows;r++) out[r]=dot(matrix+r*cols,input,cols);
  }
  void norm(const float* scale) {
    float inv=1.f/sqrtf(dot(x,x,D)/D+1e-5f);
    for(int i=0;i<D;i++) z[i]=scale[i]*(inv*x[i]);
  }
  static void rotate(float *v,int n,const float *s,const float *c) {
    for(int i=0;i<n;i+=2) {
      int j=(i%H)/2;
      float u=v[i], w=v[i+1];
      v[i]=u*c[j]-w*s[j];v[i+1]=u*s[j]+w*c[j];
    }
  }
  void attend(int layer,int pos) {
    for(int h=0;h<D/H;h++) {
      float maximum=-INFINITY;
      int group=(h/2)*H;
      for(int i=0;i<=pos;i++) {
        att[i]=dot(q+h*H,cache->key[layer][i]+group,H)/sqrtf(float(H));
        if(att[i]>maximum) maximum=att[i];
      }
      float sum=0;
      for(int i=0;i<=pos;i++) {att[i]=expf(att[i]-maximum);sum+=att[i];}
      float *out=a+h*H;
      memset(out,0,sizeof(float)*H);
      for(int i=0;i<=pos;i++) {
        const float *v=cache->value[layer][i]+group;
        float p=att[i]/sum;
        for(int j=0;j<H;j++) out[j]+=p*v[j];
      }
    }
  }
  int step(int token,int pos,bool predict) {
    if(token<0 || token>=V || pos<0 || pos>=T) return -1;
    const float *rn=model+D*V, *wq=rn+L*D, *wk=wq+L*D*D, *wv=wk+L*K*D;
    const float *wo=wv+L*K*D, *fn=wo+L*D*D, *w1=fn+L*D;
    const float *w2=w1+L*F*D, *w3=w2+L*D*F, *last=w3+L*F*D;

    memcpy(x,model+token*D,sizeof x);
    float s[8],c[8];
    for(int j=0;j<8;j++) {
      const float freq[]={1.f,.316227766f,.1f,.0316227766f,.01f,.00316227766f,.001f,.000316227766f};
      s[j]=sinf(pos*freq[j]); c[j]=cosf(pos*freq[j]);
    }
    for(int l=0;l<L;l++) {
      norm(rn+l*D);
      linear(q,wq+l*D*D,z,D,D);
      linear(cache->key[l][pos],wk+l*K*D,z,K,D);
      linear(cache->value[l][pos],wv+l*K*D,z,K,D);
      rotate(q,D,s,c);rotate(cache->key[l][pos],K,s,c);
      attend(l,pos);
      linear(z,wo+l*D*D,a,D,D);
      for(int i=0;i<D;i++) x[i]+=z[i];
      norm(fn+l*D);
      linear(gate,w1+l*F*D,z,F,D);
      linear(up,w3+l*F*D,z,F,D);
      for(int i=0;i<F;i++) gate[i]=(gate[i]*(1.f/(1.f+expf(-gate[i]))))*up[i];
      linear(a,w2+l*D*F,gate,D,F);
      for(int i=0;i<D;i++) x[i]+=a[i];
    }
    if(!predict) return 0;
    norm(last);
    int top=-1;float best=-INFINITY;
    for(int i=0;i<viEnd;i++) {
      if(i!=2 && i<viStart) continue;
      float score=dot(model+i*D,z,D);
      if(!std::isfinite(score)) return -1;
      if(score>best){best=score;top=i;}
    }
    return top;
  }
};
}
