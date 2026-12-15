#pragma once
// Fixed-shape FP32 transformer for karpathy/tinyllamas Stories260K.
// Architecture and file layout follow llama2.c (MIT, docs/tinyllamas-LICENSE.txt).
#include <cmath>
#include <cstdint>
#include <cstring>
namespace tiny {
constexpr int D=64, F=172, H=8, K=32, L=5, V=512, T=128, MaxInput=64, MaxOutput=60;
extern const float weights[260032];
extern const char pieces[253][8];
struct Cache { float key[L][T][K], value[L][T][K]; };
struct Context {
  float x[D], z[D], a[D], q[D], gate[F], up[F], att[T];
  uint16_t tokens[MaxInput+2];
  int length;
  Cache *cache;

  static int lookup(const char *word) {
    for(int i=0;i<253;i++) if(!strcmp(word,pieces[i])) return i+259;
    return -1;
  }
  bool encode(const char *prompt) {
    size_t n=strlen(prompt);
    if(!n || n>MaxInput) return false;
    tokens[0]=1;
    length=1;
    for(size_t i=0;i<=n;i++) {
      char c=i?prompt[i-1]:' ';
      if(c<32 || c>126) return false;
      char one[]={c,0};
      int token=lookup(one);
      tokens[length++]=token<0?int(c)+3:token;
    }
    // Merge the highest scoring pair first (rank encoded by token index).
    while(true) {
      int best=V,index=-1;
      for(int i=1;i+1<length;i++) {
        int left=tokens[i]-259, right=tokens[i+1]-259;
        if(left<0 || right<0) continue;
        char pair[16];
        strcpy(pair,pieces[left]); strcat(pair,pieces[right]);
        int id=lookup(pair);
        if(id>=0 && id<best) {best=id;index=i;}
      }
      if(index<0) return true;
      tokens[index]=best;
      memmove(tokens+index+1,tokens+index+2,sizeof(tokens[0])*(length-index-2));
      --length;
    }
  }
  static float dot(const float* a,const float* b,int n) {
    float result=0;
    for(int i=0;i<n;++i) result+=a[i]*b[i];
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
  int step(int token,int pos,bool predict,const float* model=weights) {
    if(token<0 || token>=V || pos<0 || pos>=T) return -1;
    const float *rn=model+D*V, *wq=rn+L*D, *wk=wq+L*D*D, *wv=wk+L*K*D;
    const float *wo=wv+L*K*D, *fn=wo+L*D*D, *w1=fn+L*D;
    const float *w2=w1+L*F*D, *w3=w2+L*D*F, *last=w3+L*F*D;
    static_assert(V*D+L*(2*D+2*D*D+2*K*D+3*D*F)+D==260032,"weight layout");
    memcpy(x,model+token*D,sizeof x);
    float s[4],c[4];
    for(int j=0;j<4;j++) {
      const float freq[]={1.f,.1f,.01f,.001f};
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
    for(int i=0;i<V;i++) {
      float score=dot(model+i*D,z,D);
      if(!std::isfinite(score)) return -1;
      if(score>best){best=score;top=i;}
    }
    return top;
  }
  // Emit only new text. Cache slots are written before use in every request.
  template<class Sink,class Yield>
  int generate(const char *prompt,Sink send,Yield pause) {
    if(!cache || !encode(prompt)) return -1;
    int n=0, token=1;
    for(int pos=0;pos<T && n<MaxOutput;pos++) {
      bool predict=pos+1>=length;
      int next=step(token,pos,predict);
      pause();
      if(next<0) return -1;
      if(!predict){token=tokens[pos+1];continue;}
      if(next<3) break;
      char fallback[]={char(next-3),0};
      if(next<259 && (next<35 || next>129)) break;
      const char *piece=next<259?fallback:pieces[next-259];
      if(!send(piece)) return -2;
      ++n; token=next;
      if(n>=16 && strpbrk(piece,".!?")) break;
    }
    return n;
  }
};
}
