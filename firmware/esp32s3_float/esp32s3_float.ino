#include <Arduino.h>
#include <algorithm>
#include <cmath>
#include <memory>
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "miniz.h"
#include "mbedtls/sha256.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "model_blob.h"
#include "fruit_session.h"
#include "float_fixtures.h"
#ifndef COCO_MODEL_RAW
#define COCO_MODEL_RAW 0
#endif
constexpr size_t kArenaBytes=64*1024;
constexpr int kTrials=10;
using Buffer=std::unique_ptr<uint8_t,decltype(&heap_caps_free)>;

bool run(const uint8_t* modelBytes) {
  Buffer arena(static_cast<uint8_t*>(heap_caps_malloc(kArenaBytes,MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),heap_caps_free);
  if(!arena){Serial.println("FAIL arena_alloc");return false;}
  tflite::MicroMutableOpResolver<13> resolver;
  resolver.AddMul();resolver.AddAdd();resolver.AddConv2D();
  resolver.AddMaxPool2D();resolver.AddAveragePool2D();resolver.AddShape();
  resolver.AddStridedSlice();resolver.AddPack();resolver.AddReshape();
  resolver.AddFullyConnected();resolver.AddSoftmax();resolver.AddMean();resolver.AddDequantize();
  const auto* model=tflite::GetModel(modelBytes);
  if(model->version()!=TFLITE_SCHEMA_VERSION){Serial.println("FAIL schema");return false;}
  tflite::MicroInterpreter interpreter(model,resolver,arena.get(),kArenaBytes);
  if(interpreter.AllocateTensors()!=kTfLiteOk){Serial.println("FAIL AllocateTensors");return false;}
  auto* input=interpreter.input(0);auto* output=interpreter.output(0);
  Serial.printf("ALLOC arena_reserve=%u arena_used=%u free_internal=%u free_psram=%u input_type=%d output_type=%d\n",unsigned(kArenaBytes),unsigned(interpreter.arena_used_bytes()),heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),input->type,output->type);
  if(input->type!=kTfLiteFloat32 || output->type!=kTfLiteFloat32 || input->bytes!=3200 || output->bytes!=12){Serial.println("FAIL tensor_types");return false;}
  unsigned failures=0,classFailures=0;float maxError=0;
  int64_t allStart=esp_timer_get_time();
  for(unsigned i=0;i<kVectorCount;++i){
    memcpy(input->data.f,kInputs[i],3200);
    if(interpreter.Invoke()!=kTfLiteOk){++failures;continue;}
    int pred=0,expected=0;float error=0;
    for(int c=0;c<3;++c){
      if(!std::isfinite(output->data.f[c])){++failures;error=1;}
      error=std::max(error,std::abs(output->data.f[c]-kExpected[i][c]));
      if(output->data.f[c]>output->data.f[pred])pred=c;
      if(kExpected[i][c]>kExpected[i][expected])expected=c;
    }
    maxError=std::max(maxError,error);
    if(error>1e-4f)++failures;
    if(pred!=expected)++classFailures;
    Serial.printf("VECTOR index=%u out=%.8f,%.8f,%.8f pred=%d expected=%d max_error=%.9f\n",i,output->data.f[0],output->data.f[1],output->data.f[2],pred,expected,error);
  }
  Serial.printf("FULL_TEST n=%u failures=%u class_failures=%u max_score_error=%.9f elapsed_us=%lld\n",kVectorCount,failures,classFailures,maxError,(long long)(esp_timer_get_time()-allStart));
  uint32_t us[kTrials];unsigned timingFailures=0;
  for(int i=0;i<kTrials;++i){
    memcpy(input->data.f,kInputs[0],3200);
    int64_t start=esp_timer_get_time();
    auto status=interpreter.Invoke();us[i]=uint32_t(esp_timer_get_time()-start);
    if(status!=kTfLiteOk){++timingFailures;continue;}
    for(int c=0;c<3;++c)if(!std::isfinite(output->data.f[c]) || std::abs(output->data.f[c]-kExpected[0][c])>1e-4f)++timingFailures;
  }
  std::sort(us,us+kTrials);
  Serial.printf("BENCH raw=%d mhz=%d n=%d min_us=%u median_us=%u p95_us=%u max_us=%u failures=%u\n",COCO_MODEL_RAW,getCpuFrequencyMhz(),kTrials,us[0],us[kTrials/2],us[kTrials-1],us[kTrials-1],timingFailures);
  // Replaying one fixture checks caching and execution, not fruit accuracy.
  auto session=std::unique_ptr<coco::FloatFruitSession>(new coco::FloatFruitSession());
  session->begin(100);
  for(unsigned i=1;i<=5;++i)session->enqueue(100,i,kInputs[4],true);
  session->finish(100);
  int64_t sessionStart=esp_timer_get_time();
  while(const float* features=session->next()) {
    memcpy(input->data.f,features,3200);
    if(interpreter.Invoke()!=kTfLiteOk || !session->submit(output->data.f)){session->fail();break;}
  }
  auto result=session->result();
  bool sessionOk=result.taps==5 && result.state==coco::FruitState::Accepted && result.class_id==2;
  Serial.printf("FLOAT_SESSION raw=%d taps=%u accepted=%d class=%d elapsed_us=%lld cache_bytes=%u\n",COCO_MODEL_RAW,result.taps,result.state==coco::FruitState::Accepted,result.class_id,(long long)(esp_timer_get_time()-sessionStart),unsigned(sizeof(*session)));
  return failures==0 && classFailures==0 && timingFailures==0 && sessionOk;
}
void setup(){
  Serial.begin(115200);delay(3000);setCpuFrequencyMhz(240);
  Serial.printf("COCO_FLOAT_BEGIN raw=%d chip=%s rev=%d flash=%u psram=%u blob_bytes=%u model_bytes=%u\n",COCO_MODEL_RAW,ESP.getChipModel(),ESP.getChipRevision(),ESP.getFlashChipSize(),ESP.getPsramSize(),kModelBlobSize,kRawModelSize);
  Buffer unpacked(nullptr,heap_caps_free);
  const uint8_t* modelBytes=kModelBlob;
  if(!COCO_MODEL_RAW){
    unpacked.reset(static_cast<uint8_t*>(heap_caps_malloc(kRawModelSize,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)));
    if(!unpacked){Serial.println("FAIL model_alloc");return;}
    int64_t start=esp_timer_get_time();
    // Keep inflater state on the heap instead of the Arduino task stack.
    std::unique_ptr<tinfl_decompressor,decltype(&heap_caps_free)> inflater(
      static_cast<tinfl_decompressor*>(heap_caps_malloc(sizeof(tinfl_decompressor),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),heap_caps_free);
    if(!inflater){Serial.println("FAIL inflater_alloc");return;}
    tinfl_init(inflater.get());
    size_t consumed=kModelBlobSize,written=kRawModelSize;
    auto status=tinfl_decompress(inflater.get(),kModelBlob,&consumed,unpacked.get(),unpacked.get(),&written,TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
    Serial.printf("UNPACK status=%d bytes=%u consumed=%u inflater_bytes=%u elapsed_us=%lld\n",int(status),unsigned(written),unsigned(consumed),unsigned(sizeof(tinfl_decompressor)),(long long)(esp_timer_get_time()-start));
    if(status!=TINFL_STATUS_DONE || written!=kRawModelSize || consumed!=kModelBlobSize){Serial.println("FAIL decompress");return;}
    modelBytes=unpacked.get();
  }
  uint8_t digest[32];
  if(mbedtls_sha256(modelBytes,kRawModelSize,digest,0)!=0){Serial.println("FAIL sha256");return;}
  char hex[65];for(int i=0;i<32;++i)snprintf(hex+2*i,3,"%02x",digest[i]);
  Serial.printf("MODEL_SHA256 %s\n",hex);
  if(strcmp(hex,kRawModelSha256)!=0){Serial.println("FAIL model_hash");return;}
  bool ok=run(modelBytes);
  Serial.printf("COCO_FLOAT_DONE raw=%d passed=%d\n",COCO_MODEL_RAW,ok);
}
void loop(){delay(1000);}
