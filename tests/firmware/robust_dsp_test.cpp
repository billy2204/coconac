#include <fstream>
#include <iostream>
#include <cmath>
#include "frontend.h"
int main(int argc,char** argv){
 if(argc!=2)return 2;std::ifstream f(argv[1],std::ios::binary);uint32_t n=0;f.read(reinterpret_cast<char*>(&n),4);if(!f||n!=54)return 3;
 coco_robust::DspWork work{};float pcm[3200],expected[640],actual[640],error=0;
 for(unsigned i=0;i<n;++i){f.read(reinterpret_cast<char*>(pcm),sizeof(pcm));f.read(reinterpret_cast<char*>(expected),sizeof(expected));if(!f||!coco_robust::logMel(pcm,actual,work))return 4;for(unsigned j=0;j<640;++j)error=std::max(error,std::abs(actual[j]-expected[j]));}
 pcm[0]=NAN;if(coco_robust::logMel(pcm,actual,work)){std::cout<<"FAIL nonfinite input accepted\n";return 5;}
 std::fill(pcm,pcm+3200,0.0f);if(coco_robust::logMel(pcm,actual,work)||coco_robust::logMel(nullptr,actual,work)||coco_robust::logMel(pcm,nullptr,work))return 6;
 std::cout<<"NATIVE_DSP n="<<n<<" max_error="<<error<<"\n";return error<=2e-4f?0:1;
}
