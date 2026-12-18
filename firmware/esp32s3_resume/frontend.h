#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include "assets.h"
#ifdef ARDUINO
#include "esp_dsp.h"
#endif
namespace coco_resume {
constexpr unsigned kMaxSamples=48000,kWindowSamples=3200,kFeatures=800;
struct RawWork {float filtered[kMaxSamples],rms[3000];int peaks[3000],ranked[3000];bool alive[3000];};
struct alignas(16) MelWork {float fft[1024],power0[257],power1[257];};
inline bool initDsp(){
#ifdef ARDUINO
 return dsps_fft2r_init_fc32(nullptr,512)==ESP_OK;
#else
 return true;
#endif
}
inline void fft(float* a){
#ifdef ARDUINO
 dsps_fft2r_fc32(a,512);dsps_bit_rev_fc32(a,512);
#else
 for(unsigned i=1,j=0;i<512;++i){unsigned bit=256;for(;j&bit;bit>>=1)j^=bit;j^=bit;if(i<j){std::swap(a[2*i],a[2*j]);std::swap(a[2*i+1],a[2*j+1]);}}
 for(unsigned len=2;len<=512;len<<=1)for(unsigned base=0;base<512;base+=len)for(unsigned j=0;j<len/2;++j){unsigned b=2*(base+j+len/2),p=2*(base+j),tw=2*j*(512/len);float re=a[b]*kTwiddle[tw]-a[b+1]*kTwiddle[tw+1],im=a[b]*kTwiddle[tw+1]+a[b+1]*kTwiddle[tw],ar=a[p],ai=a[p+1];a[p]=ar+re;a[p+1]=ai+im;a[b]=ar-re;a[b+1]=ai-im;}
#endif
}
inline bool logMel(const float* x,float* out,MelWork& w){
 if(!x||!out)return false;float peak=0;for(unsigned i=0;i<3200;++i){if(!std::isfinite(x[i]))return false;peak=std::max(peak,std::abs(x[i]));}if(peak<=1e-8f)return false;
 for(int t=0;t<20;t+=2){
  for(int j=0;j<512;++j){int a=t*160-256+j,b=(t+1)*160-256+j;w.fft[2*j]=(a>=0&&a<3200?x[a]:0)*kWindow[j];w.fft[2*j+1]=(b>=0&&b<3200?x[b]:0)*kWindow[j];}fft(w.fft);
  for(unsigned k=0;k<257;++k){unsigned nk=(512-k)%512;float ar=w.fft[2*k],ai=w.fft[2*k+1],br=w.fft[2*nk],bi=w.fft[2*nk+1];float r0=.5f*(ar+br),i0=.5f*(ai-bi),r1=.5f*(ai+bi),i1=.5f*(br-ar);w.power0[k]=r0*r0+i0*i0;w.power1[k]=r1*r1+i1*i1;}
  for(unsigned m=0;m<40;++m){float a=0,b=0;for(unsigned j=kMelOffsets[m];j<kMelOffsets[m+1];++j){unsigned bin=kMelBins[j];float weight=kMelWeights[j];a+=weight*w.power0[bin];b+=weight*w.power1[bin];}a=std::log(a+1e-6f);b=std::log(b+1e-6f);if(!std::isfinite(a)||!std::isfinite(b))return false;out[m*20+t]=a;out[m*20+t+1]=b;}
 }return true;
}
// scipy find_peaks order: height, distance, then prominence. Plateau midpoint
// rounds down. Equal-height distance ties prefer the rightmost peak.
inline unsigned detect(const int16_t* pcm,unsigned n,unsigned onsets[4],RawWork& w){
 if(!pcm||!onsets||n<80||n>kMaxSamples)return 0;float state[4]={},signalPeak=0;
 for(unsigned i=0;i<n;++i){float x=float(pcm[i])/32768.f;for(unsigned s=0;s<2;++s){const float* b=kSos+6*s;float y=b[0]*x+state[2*s];state[2*s]=(b[1]*x-b[4]*y)+state[2*s+1];state[2*s+1]=b[2]*x-b[5]*y;x=y;}w.filtered[i]=x;signalPeak=std::max(signalPeak,std::abs(x));}
 if(signalPeak<=1e-8f)return 0;unsigned count=1+(n-80)/16,maxpos=0;float maximum=0;
 for(unsigned i=0;i<count;++i){float sum=0;for(unsigned j=0;j<80;++j){float x=w.filtered[i*16+j];sum+=x*x;}w.rms[i]=std::sqrt(sum/80.f+1e-12f);if(w.rms[i]>maximum){maximum=w.rms[i];maxpos=i;}}
 unsigned np=0;
 for(unsigned i=1;i+1<count;){if(w.rms[i-1]<w.rms[i]){unsigned end=i;while(end+1<count&&w.rms[end+1]==w.rms[i])++end;if(end+1<count&&w.rms[end+1]<w.rms[i]&&w.rms[i]>=.25f*maximum)w.peaks[np++]=int((i+end)/2);i=end+1;}else ++i;}
 for(unsigned i=0;i<np;++i){w.ranked[i]=i;w.alive[i]=true;}
 std::sort(w.ranked,w.ranked+np,[&](int a,int b){float x=w.rms[w.peaks[a]],y=w.rms[w.peaks[b]];return x==y?w.peaks[a]>w.peaks[b]:x>y;});
 for(unsigned r=0;r<np;++r){int i=w.ranked[r];if(!w.alive[i])continue;for(unsigned j=0;j<np;++j)if(int(j)!=i&&std::abs(w.peaks[j]-w.peaks[i])<320)w.alive[j]=false;}
 unsigned selected[4]={},ns=0;
 for(unsigned r=0;r<np&&ns<4;++r){int i=w.ranked[r];if(!w.alive[i])continue;int p=w.peaks[i];float h=w.rms[p],left=h,right=h;for(int j=p;j>=0&&w.rms[j]<=h;--j)left=std::min(left,w.rms[j]);for(unsigned j=p;j<count&&w.rms[j]<=h;++j)right=std::min(right,w.rms[j]);if(h-std::max(left,right)>=.18f*maximum)selected[ns++]=p;}
 if(!ns)selected[ns++]=maxpos;std::sort(selected,selected+ns);
 for(unsigned i=0;i<ns;++i){unsigned p=selected[i],q=p,limit=p>40?p-40:0;float threshold=std::max(1e-7f,.15f*w.rms[p]);while(q>limit&&w.rms[q-1]>=threshold)--q;onsets[i]=q*16;}return ns;
}
inline bool cut(const RawWork& w,unsigned n,unsigned onset,float* out){
 if(!out||n<80||n>kMaxSamples||onset>=n)return false;float peak=0;
 for(unsigned i=0;i<3200;++i){int pos=int(onset)-160+int(i);float x=(pos>=0&&pos<int(n))?w.filtered[pos]:0;out[i]=x;peak=std::max(peak,std::abs(x));}if(peak<=1e-8f||!std::isfinite(peak))return false;for(unsigned i=0;i<3200;++i)out[i]=out[i]/peak;return true;
}
}
