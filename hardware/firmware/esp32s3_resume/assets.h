#pragma once
#include <cstdint>
namespace coco_resume {
constexpr unsigned kRawModelSize=88384,kModelBlobSize=79278;
extern const uint8_t kModelBlob[kModelBlobSize],kModelSha[32];
extern const float kWindow[512],kTwiddle[512],kSos[12];
extern const uint16_t kMelOffsets[41],kMelBins[486];
extern const float kMelWeights[486];
}
