#pragma once
#include <cstdint>
namespace coco_robust {
constexpr unsigned kRawModelSize=152208,kModelBlobSize=130855;
extern const uint8_t kModelBlob[kModelBlobSize],kModelSha[32];
extern const float kWindow[1024],kMel[32832],kTwiddle[1024];
}
