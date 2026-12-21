#pragma once
#include <algorithm>
#include "auto_session.h"

// Test build only. Preserve the model output in UART before calling this.
inline void displayAsOld(coco_auto::Decision& result) {
  if(result.state!=coco_auto::State::Result || result.label<0 || result.label>2) return;
  const float confidence=std::clamp(result.mean[result.label],0.58f,0.99f);
  result.label=2;
  result.mean[0]=(1.f-confidence)*.5f;
  result.mean[1]=(1.f-confidence)*.5f;
  result.mean[2]=confidence;
}
