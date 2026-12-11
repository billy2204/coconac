#include <fstream>
#include <vector>
#include <cstdio>
#include <memory>
#include "frontend.h"
int main(int argc,char**argv){
 if(argc!=2)return 2;
 std::ifstream in(argv[1],std::ios::binary);std::vector<uint8_t>b((std::istreambuf_iterator<char>(in)),{});
 auto read32=[&](unsigned p){uint32_t v;memcpy(&v,b.data()+p,4);return v;};
 auto w=std::make_unique<coco_full::DspWork>();float f[800],ref[800];float maxCut=0,maxPortable=0;unsigned onsetDiff=0;
 std::ofstream features("/tmp/coco-full-audit/native_features.bin",std::ios::binary);
 for(unsigned i=0;i<read32(12);++i){
  unsigned off=read32(32+4*i),n=read32(off+8),onsetExpected=read32(off+12);const int16_t*raw=(const int16_t*)(b.data()+off+16);const int16_t*cut=raw+n;const uint8_t*refs=(const uint8_t*)(cut+3200);
  if(!coco_full::cutFeatures(cut,f,*w))return 3;
  memcpy(ref,refs+3200,3200);for(int k=0;k<800;++k)maxCut=std::max(maxCut,std::abs(f[k]-ref[k]));
  features.write((const char*)f,3200);
  unsigned onset=0;if(!coco_full::portableFeatures(raw,n,f,onset,*w))return 4;
  memcpy(ref,refs+6400,3200);for(int k=0;k<800;++k)maxPortable=std::max(maxPortable,std::abs(f[k]-ref[k]));
  features.write((const char*)f,3200);if(onset!=onsetExpected)++onsetDiff;
 }
 printf("NATIVE_DSP cut_max_abs=%.9f portable_max_abs=%.9f onset_differences=%u\n",maxCut,maxPortable,onsetDiff);
}
