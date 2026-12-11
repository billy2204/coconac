#pragma once
#include <stdint.h>
extern const float kWindow[512];
extern const float kMel[10280];
extern const float kTwiddle[512];
extern const float kSos[12];
extern const unsigned char kModelRaw[90428];
extern const unsigned char kModelPacked[74932];
constexpr unsigned kModelSize=90428,kPackedSize=74932,kFixtureSize=5812044;
constexpr char kModelSha[]="44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432";
constexpr char kFixtureSha[]="8761c92080a2c77097511369ede672efe1b3f6c173b9ee257535509e06421a5c";
