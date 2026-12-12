#include <Arduino.h>
#include <algorithm>
#include <cmath>
#include <memory>
#include "esp_heap_caps.h"
#include "esp_ota_ops.h"
#include "esp_timer.h"
#include "miniz.h"
#include "mbedtls/sha256.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "assets.h"
#include "frontend.h"
#include "verification_fixture.h" // generated externally; contains public-data cut windows, never commit raw audio
using namespace coco_robust;
using Buffer=std::unique_ptr<uint8_t,decltype(&heap_caps_free)>;
constexpr size_t kArena=256*1024;
void setup(){
 Serial.begin(115200);delay(3000);setCpuFrequencyMhz(240);
 auto* part=esp_ota_get_running_partition();
 Serial.printf("ROBUST_BEGIN chip=%s rev=%d efuse_mac_raw=%012llx flash=%u psram=%u cpu=%d app_partition=%u app_bytes=%u\n",ESP.getChipModel(),ESP.getChipRevision(),(unsigned long long)ESP.getEfuseMac(),ESP.getFlashChipSize(),ESP.getPsramSize(),getCpuFrequencyMhz(),part?unsigned(part->size):0,ESP.getSketchSize());
 Buffer modelBytes(static_cast<uint8_t*>(heap_caps_malloc(kRawModelSize,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 Buffer arena(static_cast<uint8_t*>(heap_caps_malloc(kArena,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 Buffer dspBytes(static_cast<uint8_t*>(heap_caps_malloc(sizeof(DspWork),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 Buffer featBytes(static_cast<uint8_t*>(heap_caps_malloc(640*sizeof(float),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 if(!modelBytes||!arena||!dspBytes||!featBytes){Serial.println("FAIL alloc");return;}
 std::unique_ptr<tinfl_decompressor,decltype(&heap_caps_free)> inflater(static_cast<tinfl_decompressor*>(heap_caps_malloc(sizeof(tinfl_decompressor),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),heap_caps_free);
 if(!inflater){Serial.println("FAIL inflater_alloc");return;}tinfl_init(inflater.get());size_t consumed=kModelBlobSize,written=kRawModelSize;auto status=tinfl_decompress(inflater.get(),kModelBlob,&consumed,modelBytes.get(),modelBytes.get(),&written,TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
 if(status!=TINFL_STATUS_DONE||written!=kRawModelSize||consumed!=kModelBlobSize){Serial.println("FAIL decompress");return;}
 uint8_t sha[32];mbedtls_sha256(modelBytes.get(),kRawModelSize,sha,0);bool match=memcmp(sha,kModelSha,32)==0;
 Serial.print("MODEL_SHA256 ");for(unsigned i=0;i<32;++i)Serial.printf("%02x",sha[i]);Serial.printf(" match=%d raw=%u packed=%u\n",match,kRawModelSize,kModelBlobSize);if(!match){Serial.println("FAIL hash");return;}
 inflater.reset();tflite::MicroMutableOpResolver<13> resolver;
 resolver.AddMul();resolver.AddAdd();resolver.AddConv2D();resolver.AddMaxPool2D();resolver.AddAveragePool2D();resolver.AddShape();resolver.AddStridedSlice();resolver.AddPack();resolver.AddReshape();resolver.AddFullyConnected();resolver.AddSoftmax();resolver.AddMean();resolver.AddDequantize();
 auto* model=tflite::GetModel(modelBytes.get());if(model->version()!=TFLITE_SCHEMA_VERSION){Serial.println("FAIL schema");return;}
 tflite::MicroInterpreter it(model,resolver,arena.get(),kArena);if(it.AllocateTensors()!=kTfLiteOk){Serial.println("FAIL AllocateTensors");return;}
 auto* input=it.input(0);auto* output=it.output(0);
 if(input->type!=kTfLiteFloat32||output->type!=kTfLiteFloat32||input->bytes!=2560||output->bytes!=12){Serial.println("FAIL types_shape");return;}
 Serial.printf("ALLOC arena_reserve=%u arena_used=%u free_internal=%u free_psram=%u dsp_bytes=%u stack_free=%u\n",unsigned(kArena),unsigned(it.arena_used_bytes()),heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),unsigned(sizeof(DspWork)),unsigned(uxTaskGetStackHighWaterMark(nullptr)));
 auto& dsp=*reinterpret_cast<DspWork*>(dspBytes.get());float* feat=reinterpret_cast<float*>(featBytes.get());
 {Buffer badBytes(static_cast<uint8_t*>(heap_caps_malloc(3200*sizeof(float),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);if(!badBytes){Serial.println("FAIL fault_buffer_alloc");return;}float* bad=reinterpret_cast<float*>(badBytes.get());memset(bad,0,3200*sizeof(float));bool silence=!logMel(bad,feat,dsp);bad[0]=NAN;bool nan=!logMel(bad,feat,dsp);bool null=!logMel(nullptr,feat,dsp);Serial.printf("FAULTS no_signal_rejected=%d nan_rejected=%d null_rejected=%d\n",silence,nan,null);if(!silence||!nan||!null){Serial.println("FAIL dsp_guard");return;}}
 unsigned failures=0,classFail=0;float maxFeature=0,maxScore=0;uint32_t dsps[kCount]={},invokes[kCount]={};
 for(unsigned i=0;i<kCount;++i){
  int64_t start=esp_timer_get_time();bool ok=logMel(kPcm[i],feat,dsp);dsps[i]=uint32_t(esp_timer_get_time()-start);if(!ok){Serial.println("FAIL dsp_vector");return;}float fe=0;for(unsigned j=0;j<640;++j)fe=std::max(fe,std::abs(feat[j]-kFeatures[i][j]));maxFeature=std::max(maxFeature,fe);
  memcpy(input->data.f,feat,2560);start=esp_timer_get_time();auto code=it.Invoke();invokes[i]=uint32_t(esp_timer_get_time()-start);if(code!=kTfLiteOk){Serial.println("FAIL invoke");return;}
  float error=0;int pred=0,expected=0;
  for(unsigned c=0;c<3;++c){if(!std::isfinite(output->data.f[c])){Serial.println("FAIL nonfinite_output");return;}error=std::max(error,std::abs(output->data.f[c]-kScores[i][c]));if(output->data.f[c]>output->data.f[pred])pred=c;if(kScores[i][c]>kScores[i][expected])expected=c;}
  if(error>1e-4f)++failures;if(pred!=expected)++classFail;maxScore=std::max(maxScore,error);
  Serial.printf("VECTOR i=%u pred=%d expected=%d feature_error=%.9f score_error=%.9f dsp_us=%u invoke_us=%u\n",i,pred,expected,fe,error,dsps[i],invokes[i]);
 }
 uint32_t times[30];for(unsigned i=0;i<30;++i){memcpy(input->data.f,kFeatures[i%kCount],2560);int64_t begin=esp_timer_get_time();if(it.Invoke()!=kTfLiteOk)++failures;times[i]=uint32_t(esp_timer_get_time()-begin);for(unsigned c=0;c<3;++c)if(!std::isfinite(output->data.f[c])||std::abs(output->data.f[c]-kScores[i%kCount][c])>1e-4f)++failures;Serial.printf("BENCH i=%u invoke_us=%u\n",i,times[i]);}
 std::sort(times,times+30);std::sort(dsps,dsps+kCount);std::sort(invokes,invokes+kCount);
 Serial.printf("ROBUST_TEST n=%u failures=%u class_failures=%u max_feature_error=%.9f max_score_error=%.9f dsp_median_us=%u invoke_median_us=%u invoke_p95_us=%u bench30_median_us=%u bench30_p95_us=%u free_internal=%u free_psram=%u stack_free=%u\n",kCount,failures,classFail,maxFeature,maxScore,dsps[kCount/2],invokes[kCount/2],invokes[(kCount*95)/100],times[15],times[28],heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),unsigned(uxTaskGetStackHighWaterMark(nullptr)));
 Serial.println(failures==0&&classFail==0?"ROBUST_READY":"ROBUST_FAILED");
}
void loop(){delay(1000);}
