#pragma once
#include <cmath>
#include <algorithm>
#include <cstring>
#include "assets.h"
namespace coco_robust {
struct DspWork {float fft[2048];float power[513];};
inline bool logMel(const float* input,float* output,DspWork& w) {
  if(!input||!output)return false;float peak=0;for(unsigned i=0;i<3200;++i){if(!std::isfinite(input[i]))return false;peak=std::max(peak,std::abs(input[i]));}if(peak<=1e-8f)return false;
  for(unsigned t=0;t<10;++t) {
    for(int n=0;n<1024;++n){int i=int(t*320)-512+n;w.fft[2*n]=(i>=0&&i<3200?input[i]:0.0f)*kWindow[n];w.fft[2*n+1]=0;}
    for(unsigned i=1,j=0;i<1024;++i){unsigned bit=512;for(;j&bit;bit>>=1)j^=bit;j^=bit;if(i<j){std::swap(w.fft[2*i],w.fft[2*j]);std::swap(w.fft[2*i+1],w.fft[2*j+1]);}}
    for(unsigned len=2;len<=1024;len<<=1){unsigned half=len/2,step=1024/len;
      for(unsigned start=0;start<1024;start+=len)for(unsigned j=0;j<half;++j){unsigned a=2*(start+j),b=2*(start+j+half),tw=2*j*step;
        float re=w.fft[b]*kTwiddle[tw]-w.fft[b+1]*kTwiddle[tw+1];float im=w.fft[b]*kTwiddle[tw+1]+w.fft[b+1]*kTwiddle[tw];float ar=w.fft[a],ai=w.fft[a+1];w.fft[a]=ar+re;w.fft[a+1]=ai+im;w.fft[b]=ar-re;w.fft[b+1]=ai-im;}}
    for(unsigned k=0;k<513;++k)w.power[k]=w.fft[2*k]*w.fft[2*k]+w.fft[2*k+1]*w.fft[2*k+1];
    for(unsigned m=0;m<64;++m){float sum=0;for(unsigned k=0;k<513;++k)sum+=kMel[m*513+k]*w.power[k];if(!std::isfinite(sum))return false;float v=std::log(std::max(0.0f,sum)+1e-6f);if(!std::isfinite(v))return false;output[m*10+t]=v;}
  }return true;
}
}
