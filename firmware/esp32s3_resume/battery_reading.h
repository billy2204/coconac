#pragma once
#include <stdint.h>
#include <algorithm>

namespace coco_battery {
struct Reading {
  uint16_t mv;
  uint8_t percent;
  bool present;
};

constexpr uint16_t kHigh=8400, kEmpty=6400;
constexpr uint64_t kCalibratedBoard=0xc878e48fcba4ULL;
// 2026-12-16: ten nominal-divider readings averaged 8605.8 mV.
// User's meter read 8210 mV at full charge. One-point gain, no offset.
constexpr uint16_t kMeterFull=8210;
inline uint16_t corrected(uint16_t nominal, uint64_t board) {
  if (board!=kCalibratedBoard) return nominal;
  return uint16_t((uint32_t(nominal)*82100u+43029u)/86058u);
}
constexpr unsigned kCount=32;
struct Batch {
  uint16_t pinMv;
  uint16_t spreadMv;
  uint16_t packMv;
};

// Use the middle 16 samples. Preserve the nominal divider voltage for diagnostics.
inline Batch measure(uint16_t (&pin)[kCount]) {
  std::sort(pin,pin+kCount);
  uint32_t sum=0;
  for (unsigned i=8;i<24;++i) sum+=pin[i];
  return {uint16_t((sum+8)/16),uint16_t(pin[23]-pin[8]),uint16_t((sum+2)/5)};
}

inline Reading estimate(Batch b, Reading last, uint64_t board) {
  if (b.spreadMv>80 || b.packMv<5000 || b.pinMv>=3050) return {0,0,false};
  // Follow large steps and readings above nominal immediately. Smooth ordinary jitter.
  const uint16_t full=board==kCalibratedBoard?kMeterFull:kHigh;
  uint16_t mv=corrected(b.packMv, board);
  if (last.present && mv<=kHigh && last.mv<=kHigh &&
      std::abs(int(last.mv)-int(mv))<200)
    mv=uint16_t((3u*last.mv+mv+2)/4);
  const uint16_t range=full-kEmpty;
  const uint8_t pct=mv<=kEmpty ? 0 : mv>=full ? 100 :
      ((mv-kEmpty)*100u+range/2)/range;
  return {mv,pct,true};
}

inline void encodeStatus(Reading reading, uint8_t (&out)[3]) {
  out[0]=0;
  out[1]=reading.present ? 1 : 0;
  out[2]=0;
}
}
