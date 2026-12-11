#include <Arduino.h>
#include <algorithm>
#include <cmath>
#include <new>
#include <memory>
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/kernels/fully_connected.h"
#include "tensorflow/lite/micro/kernels/pooling.h"
#include "tensorflow/lite/micro/kernels/kernel_util.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "model_data.h"
#include "fixtures.h"
#include "full_test.h"
#include "fruit_session.h"

constexpr size_t kArenaBytes = 32 * 1024;
constexpr int kTrials = 30;
using Resolver = tflite::MicroMutableOpResolver<11>;
// Evaluate the three small dense heads explicitly with per-channel scales.
// The pooling fault was isolated separately; this path is retained because
// full-test hardware equivalence is verified for this implementation.
TfLiteStatus PerChannelFullyConnected(TfLiteContext* context, TfLiteNode* node) {
  const auto* input = tflite::micro::GetEvalInput(context, node, 0);
  const auto* weights = tflite::micro::GetEvalInput(context, node, 1);
  const auto* bias = tflite::micro::GetEvalInput(context, node, 2);
  auto* output = tflite::micro::GetEvalOutput(context, node, 0);
  if (!input || !weights || !bias || !output || input->type != kTfLiteInt8 ||
      weights->type != kTfLiteInt8 || bias->type != kTfLiteInt32 ||
      output->type != kTfLiteInt8) return kTfLiteError;
  const auto* tensors = tflite::GetModel(g_coco_model_data)->subgraphs()->Get(0)->tensors();
  const auto* inputQ = tensors->Get(node->inputs->data[0])->quantization();
  const auto* weightsQ = tensors->Get(node->inputs->data[1])->quantization();
  const auto* outputQ = tensors->Get(node->outputs->data[0])->quantization();
  if (!inputQ || !weightsQ || !outputQ || !inputQ->scale() ||
      !weightsQ->scale() || !outputQ->scale()) return kTfLiteError;
  const auto inputShape = tflite::micro::GetTensorShape(input);
  const auto weightsShape = tflite::micro::GetTensorShape(weights);
  const int depth = inputShape.Dims(inputShape.DimensionsCount()-1);
  const int channels = weightsShape.Dims(0);
  if (depth != weightsShape.Dims(1) || channels != 3 ||
      weightsQ->scale()->size() != channels) return kTfLiteError;
  const int32_t inputZero = int32_t(inputQ->zero_point()->Get(0));
  const int32_t outputZero = int32_t(outputQ->zero_point()->Get(0));
  const float inputScale = inputQ->scale()->Get(0);
  const float outputScale = outputQ->scale()->Get(0);
  const int8_t* x = tflite::micro::GetTensorData<int8_t>(input);
  const int8_t* w = tflite::micro::GetTensorData<int8_t>(weights);
  const int32_t* b = tflite::micro::GetTensorData<int32_t>(bias);
  int8_t* y = tflite::micro::GetTensorData<int8_t>(output);
  for (int c=0;c<channels;++c) {
    int32_t acc=b[c];
    for (int d=0;d<depth;++d) acc += (int32_t(x[d])-inputZero)*int32_t(w[c*depth+d]);
    const double multiplier=double(inputScale)*weightsQ->scale()->Get(c)/outputScale;
    const int32_t quantized=int32_t(std::nearbyint(double(acc)*multiplier))+outputZero;
    y[c]=int8_t(std::max<int32_t>(-128,std::min<int32_t>(127,quantized)));
  }
  return kTfLiteOk;
}


// The bundled average-pooling kernel changes many int8 values on this board.
// The reference kernel matches the canonical TFLite int8 result.
TfLiteStatus ReferenceAveragePool(TfLiteContext* context,TfLiteNode* node) {
  const auto* params=static_cast<const TfLitePoolParams*>(node->builtin_data);
  const auto* data=static_cast<const tflite::OpDataPooling*>(node->user_data);
  const auto* input=tflite::micro::GetEvalInput(context,node,0);
  auto* output=tflite::micro::GetEvalOutput(context,node,0);
  if(!params || !data || !input || !output || input->type!=kTfLiteInt8 || output->type!=kTfLiteInt8) return kTfLiteError;
  tflite::AveragePoolingEvalQuantized<int8_t>(context,node,params,data,input,output);
  return kTfLiteOk;
}

void runCase(const char* placement, uint32_t caps) {
  uint8_t* arena = static_cast<uint8_t*>(heap_caps_malloc(kArenaBytes, caps));
  if (!arena) {
    Serial.printf("ARENA_FAIL placement=%s bytes=%u largest=%u\n", placement,
                  unsigned(kArenaBytes), unsigned(heap_caps_get_largest_free_block(caps)));
    return;
  }
  std::unique_ptr<uint8_t,decltype(&heap_caps_free)> arenaOwner(arena,heap_caps_free);
  const tflite::Model* model = tflite::GetModel(g_coco_model_data);
  Resolver resolver;
  resolver.AddMul(); resolver.AddAdd(); resolver.AddConv2D();
  resolver.AddMaxPool2D();
  auto avgpool=tflite::Register_AVERAGE_POOL_2D();
  avgpool.invoke=ReferenceAveragePool;
  resolver.AddAveragePool2D(avgpool);
  resolver.AddShape(); resolver.AddStridedSlice(); resolver.AddPack(); resolver.AddReshape();
  auto dense = tflite::Register_FULLY_CONNECTED();
  dense.invoke = PerChannelFullyConnected;
  resolver.AddFullyConnected(dense); resolver.AddSoftmax();
  tflite::MicroInterpreter interpreter(model, resolver, arena, kArenaBytes);
  auto allocation = interpreter.AllocateTensors();
  Serial.printf("ALLOC placement=%s status=%d used=%u free_internal=%u\n", placement,
                int(allocation), unsigned(interpreter.arena_used_bytes()),
                unsigned(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)));
  if (allocation != kTfLiteOk) { return; }
  TfLiteTensor* input = interpreter.input(0);
  TfLiteTensor* output = interpreter.output(0);
  Serial.printf("TENSORS input_type=%d input_bytes=%u output_type=%d output_bytes=%u\n",
                input->type, unsigned(input->bytes), output->type, unsigned(output->bytes));
  if (input->type != kTfLiteInt8 || output->type != kTfLiteInt8 || input->bytes != 800 || output->bytes != 3) {
    Serial.println("TENSOR_MISMATCH"); return;
  }
  int failures = 0;
  for (int v = 0; v < 6; ++v) {
    memcpy(input->data.int8, kInputs[v], 800);
    if (interpreter.Invoke() != kTfLiteOk) { Serial.printf("INVOKE_FAIL vector=%d\n", v); ++failures; continue; }
    int maxError = 0;
    for (int j = 0; j < 3; ++j) maxError = std::max(maxError, abs(int(output->data.int8[j]) - int(kExpected[v][j])));
    if (maxError > 1) ++failures;
    Serial.printf("VECTOR placement=%s index=%d out=%d,%d,%d expected=%d,%d,%d max_error=%d\n",
      placement,v,output->data.int8[0],output->data.int8[1],output->data.int8[2],
      kExpected[v][0],kExpected[v][1],kExpected[v][2],maxError);
  }
  Serial.printf("CORRECTNESS placement=%s failures=%d\n",placement,failures);
  int fullFailures=0,classFailures=0;
  for(int v=0;v<kFullTestCount;++v) {
    memcpy(input->data.int8,kFullInputs[v],800);
    if(interpreter.Invoke()!=kTfLiteOk) { ++fullFailures;continue; }
    int error=0,pred=0,expected=0;
    for(int c=0;c<3;++c) {
      error=std::max(error,abs(int(output->data.int8[c])-int(kFullExpected[v][c])));
      if(output->data.int8[c]>output->data.int8[pred]) pred=c;
      if(kFullExpected[v][c]>kFullExpected[v][expected]) expected=c;
    }
    if(error)++fullFailures;
    if(pred!=expected)++classFailures;
  }
  Serial.printf("FULL_TEST placement=%s n=%d exact_failures=%d class_failures=%d\n",placement,kFullTestCount,fullFailures,classFailures);
  // Functional session test: the same frozen vector is replayed five times.
  // This verifies cache ownership and state, not five independent fruit taps.
  coco::FruitSession* session = new coco::FruitSession();
  session->begin(100);
  for(unsigned seq=1;seq<=5;++seq) session->enqueue(100,seq,kInputs[4],true);
  session->finish(100);
  int64_t sessionStart=esp_timer_get_time();
  while(const int8_t* features=session->next()) {
    memcpy(input->data.int8,features,800);
    if(interpreter.Invoke()!=kTfLiteOk){session->fail();break;}
    float probabilities[3];
    for(int c=0;c<3;++c) probabilities[c]=(int(output->data.int8[c])-output->params.zero_point)*output->params.scale;
    if(!session->submit(probabilities)){session->fail();break;}
  }
  auto result=session->result();
  Serial.printf("SESSION_FUNCTIONAL placement=%s replayed_fixture=4 taps=%u accepted=%d class=%d processing_us=%lld cache_bytes=%u\n",placement,result.taps,result.state==coco::FruitState::Accepted,result.class_id,(long long)(esp_timer_get_time()-sessionStart),unsigned(sizeof(*session)));
  delete session;
  for (int mhz : {80, 160, 240}) {
    if (!setCpuFrequencyMhz(mhz)) { Serial.printf("FREQ_FAIL mhz=%d\n",mhz); continue; }
    memcpy(input->data.int8,kInputs[0],800);
    interpreter.Invoke();
    uint32_t us[kTrials];
    for (int trial=0;trial<kTrials;++trial) {
      // Invoke may reuse input storage; reload before every inference.
      memcpy(input->data.int8,kInputs[0],800);
      int64_t begin=esp_timer_get_time();
      auto status=interpreter.Invoke();
      us[trial]=uint32_t(esp_timer_get_time()-begin);
      bool valid=status==kTfLiteOk;
      for(int c=0;c<3;++c) valid=valid && output->data.int8[c]==kExpected[0][c];
      if(!valid) Serial.printf("BENCH_INVOKE_FAIL trial=%d\n",trial);
    }
    std::sort(us,us+kTrials);
    uint64_t sum=0;for(uint32_t n:us)sum+=n;
    Serial.printf("BENCH placement=%s mhz=%d n=%d min_us=%u median_us=%u p95_us=%u mean_us=%u max_us=%u\n",
      placement,mhz,kTrials,us[0],us[kTrials/2],us[(kTrials*95+99)/100-1],unsigned(sum/kTrials),us[kTrials-1]);
    Serial.flush();
  }
  setCpuFrequencyMhz(240);
}

void setup() {
  Serial.begin(115200);
  delay(3000);
  Serial.printf("COCO_BENCH_BEGIN model_bytes=%u schema=%d chip=%s rev=%d cores=%d cpu=%d flash=%u psram=%u free_internal=%u free_psram=%u\n",
    g_coco_model_data_len, tflite::GetModel(g_coco_model_data)->version(),
    ESP.getChipModel(), ESP.getChipRevision(), ESP.getChipCores(),getCpuFrequencyMhz(),
    ESP.getFlashChipSize(),ESP.getPsramSize(),heap_caps_get_free_size(MALLOC_CAP_INTERNAL),
    heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
  runCase("internal",MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
  if (ESP.getPsramSize()) runCase("psram",MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  Serial.println("COCO_BENCH_DONE"); Serial.flush();
}
void loop() { delay(1000); }
