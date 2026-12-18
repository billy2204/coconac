#include <cstdio>
#include "auto_session.h"
int main(){
  float features[800],a[3],b[3];
  coco_auto::Session fruit;
  while(fread(features,sizeof(float),800,stdin)==800){
    if(fread(a,sizeof(float),3,stdin)!=3||fread(b,sizeof(float),3,stdin)!=3)return 1;
    auto r=fruit.add(a,b,coco_auto::profileDistance(features)<=coco_auto::kMaxMse,100);
    if(fruit.count==5){
      printf("%d %u %.5f %.5f %.5f\n",r.label,r.supported,r.mean[0],r.mean[1],r.mean[2]);
      fruit.clear(0);
    }
  }
  return fruit.count!=0;
}
