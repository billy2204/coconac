#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include "assets.h"
namespace coco_full {
constexpr unsigned kRate=16000,kWindowSamples=3200,kMaxSamples=48000,kFeatures=800;
struct DspWork {
  float filtered[kMaxSamples];
  float rms[3000];
  float window[kWindowSamples];
  float fft[1024];
  float power[257];
};
// PCM containers are int16; filtering, FFT, mel and model features are float32.
inline bool logMel(const float* input,float* output,DspWork& w) {
  if(!input||!output)return false;
  for(int t=0;t<20;++t) {
    for(int n=0;n<512;++n) {
      int i=t*160-256+n;
      // librosa.feature.melspectrogram defaults to constant zero padding.
      w.fft[2*n]=(i>=0&&i<3200?input[i]:0.0f)*kWindow[n];w.fft[2*n+1]=0;
    }
    for(unsigned i=1,j=0;i<512;++i) {
      unsigned bit=256;for(;j&bit;bit>>=1)j^=bit;j^=bit;
      if(i<j){std::swap(w.fft[2*i],w.fft[2*j]);std::swap(w.fft[2*i+1],w.fft[2*j+1]);}
    }
    for(unsigned len=2;len<=512;len<<=1) {
      unsigned half=len/2,step=512/len;
      for(unsigned start=0;start<512;start+=len) for(unsigned j=0;j<half;++j) {
        unsigned a=2*(start+j),b=2*(start+j+half),tw=2*j*step;
        float re=w.fft[b]*kTwiddle[tw]-w.fft[b+1]*kTwiddle[tw+1];
        float im=w.fft[b]*kTwiddle[tw+1]+w.fft[b+1]*kTwiddle[tw];
        float ar=w.fft[a],ai=w.fft[a+1];
        w.fft[a]=ar+re;w.fft[a+1]=ai+im;w.fft[b]=ar-re;w.fft[b+1]=ai-im;
      }
    }
    for(unsigned k=0;k<257;++k)w.power[k]=w.fft[2*k]*w.fft[2*k]+w.fft[2*k+1]*w.fft[2*k+1];
    for(unsigned m=0;m<40;++m) {
      float sum=0;for(unsigned k=0;k<257;++k)sum+=kMel[m*257+k]*w.power[k];
      float v=std::log(std::max(0.0f,sum)+1e-6f);
      if(!std::isfinite(v))return false;
      output[m*20+t]=v;
    }
  }
  return true;
}
inline bool cutFeatures(const int16_t* pcm,float* output,DspWork& w) {
  if(!pcm)return false;
  for(unsigned i=0;i<3200;++i)w.window[i]=float(pcm[i])/32768.0f;
  return logMel(w.window,output,w);
}
// Portable v1: zero-state causal SOS filter per clip, energy-only onset,
// 10ms pre/190ms post, peak normalize the cut window, then logMel.
inline bool portableFeatures(const int16_t* pcm,unsigned n,float* output,unsigned& onset,DspWork& w) {
  if(!pcm||n<80||n>kMaxSamples)return false;
  float state[4]={0,0,0,0};
  for(unsigned i=0;i<n;++i) {
    float x=float(pcm[i])/32768.0f;
    for(int s=0;s<2;++s) {
      const float* b=kSos+6*s;
      float y=b[0]*x+state[2*s];
      state[2*s]=(b[1]*x-b[4]*y)+state[2*s+1];
      state[2*s+1]=b[2]*x-b[5]*y;x=y;
    }
    w.filtered[i]=x;
  }
  unsigned count=1+(n-80)/16;float peak=0;
  for(unsigned i=0;i<count;++i) {
    float sum=0;for(unsigned j=0;j<80;++j){float x=w.filtered[i*16+j];sum+=x*x;}
    w.rms[i]=std::sqrt(sum/80.0f+1e-12f);peak=std::max(peak,w.rms[i]);
  }
  unsigned target=0;
  while(target+1<count && w.rms[target]<.4f*peak)++target;
  float threshold=std::max(1e-7f,.15f*peak);
  while(target>0 && w.rms[target-1]>=threshold)--target;
  onset=target*16;float maxAbs=0;
  for(unsigned i=0;i<3200;++i) {
    int pos=int(onset)-160+int(i);float v=(pos>=0 && pos<int(n))?w.filtered[pos]:0;
    w.window[i]=v;maxAbs=std::max(maxAbs,std::abs(v));
  }
  if(!std::isfinite(maxAbs)||maxAbs<=1e-8f)return false;
  for(unsigned i=0;i<3200;++i)w.window[i]=std::max(-1.0f,std::min(1.0f,w.window[i]/maxAbs));
  return logMel(w.window,output,w);
}
class AudioSource {
 public:virtual ~AudioSource()=default;
 virtual bool read(int16_t* destination,unsigned capacity,unsigned& samples)=0;
 virtual const char* description()const=0;
};
// Deliberately unconfigured. No I2S driver/pin initialization without user pins.
class I2SSource final:public AudioSource {
 public:bool read(int16_t*,unsigned,unsigned& samples)override{samples=0;return false;}
 const char* description()const override{return "I2S_NOT_CONFIGURED_NO_PINS";}
};
}
