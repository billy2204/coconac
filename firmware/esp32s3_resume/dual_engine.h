#pragma once
#include "legacy_weights.h"

// Only the loop on CPU1 may dispatch. The worker owns the original ensemble's
// interpreter on CPU0. RX on CPU0 has higher priority. Jobs share no tensors.
namespace dual {
constexpr unsigned kLegacyArena=48*1024;
static tflite::MicroInterpreter* engine=nullptr;
static TaskHandle_t worker=nullptr;
static SemaphoreHandle_t completed=nullptr;
static bool enabled=false;
static unsigned workerCore=99, ownerCore=99, jobs=0;
struct Job {
  alignas(16) float input[800];
  float scores[3];
  uint32_t elapsed;
  bool ok;
};
static Job job;

static void run(void*) {
  for (;;) {
    ulTaskNotifyTake(pdTRUE,portMAX_DELAY);
    workerCore=xPortGetCoreID();
    memcpy(engine->input(0)->data.f, job.input, sizeof(job.input));
    int64_t t=esp_timer_get_time();
    job.ok=engine->Invoke()==kTfLiteOk;
    job.elapsed=uint32_t(esp_timer_get_time()-t);
    if(job.ok) memcpy(job.scores,engine->output(0)->data.f,sizeof(job.scores));
    xSemaphoreGive(completed);
  }
}

static bool setupWorker() {
  auto* bytes=(uint8_t*)heap_caps_aligned_alloc(16,kBytes,capabilities(1));
  auto* scratch=(tinfl_decompressor*)heap_caps_malloc(sizeof(tinfl_decompressor),capabilities(1));
  if(!bytes || !scratch) { heap_caps_free(bytes); heap_caps_free(scratch); return false; }
  size_t used=sizeof(kPacked),written=kBytes;
  tinfl_init(scratch);
  auto status=tinfl_decompress(scratch,kPacked,&used,bytes,bytes,&written,
      TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
  heap_caps_free(scratch);
  uint8_t digest[32];
  if(status!=TINFL_STATUS_DONE || used!=sizeof(kPacked) || written!=kBytes ||
     mbedtls_sha256(bytes,kBytes,digest,0)!=0 || memcmp(digest,kDigest,32)) {
    heap_caps_free(bytes);
    return false;
  }
  auto* model=tflite::GetModel(bytes);
  if(model->version()!=TFLITE_SCHEMA_VERSION) return false;
  auto* memory=(uint8_t*)heap_caps_aligned_alloc(16,kLegacyArena,capabilities(0));
  if(!memory) return false;
  engine=new(std::nothrow) tflite::MicroInterpreter(model,resolver,memory,kLegacyArena);
  if(!engine || engine->AllocateTensors()!=kTfLiteOk) return false;
  auto* in=engine->input(0);
  auto* out=engine->output(0);
  if(in->type!=kTfLiteFloat32 || out->type!=kTfLiteFloat32 ||
     in->bytes!=sizeof(job.input) || out->bytes!=sizeof(job.scores)) return false;
  completed=xSemaphoreCreateBinary();
  if(!completed || xTaskCreatePinnedToCore(run,"coco-legacy",8192,nullptr,2,&worker,0)!=pdPASS)
    return false;
  enabled=true;
  return true;
}

struct Timing { uint32_t spatial=0, legacy=0, wall=0; };
static bool infer(const float* input,float* a,float* b,Timing& t,bool parallel=true) {
  if(!enabled || !ready || !finite(input,800)) return false;
  int64_t start=esp_timer_get_time();
  ownerCore=xPortGetCoreID();
  memcpy(job.input,input,sizeof(job.input));
  if(parallel) xTaskNotifyGive(worker);
  bool ok=invoke(input,a,t.spatial);
  if(!parallel) xTaskNotifyGive(worker);
  // On timeout the job may still own its input. Disable dispatch until reset.
  if(xSemaphoreTake(completed,pdMS_TO_TICKS(2500))!=pdTRUE) {
    enabled=false;
    return false;
  }
  t.legacy=job.elapsed;
  t.wall=uint32_t(esp_timer_get_time()-start);
  if(!ok || !job.ok || ownerCore!=1 || workerCore!=0) return false;
  memcpy(b,job.scores,sizeof(job.scores));
  if(!finite(b,3)) return false;
  for(auto* p : {a,b}) {
    if(std::abs(p[0]+p[1]+p[2]-1.f)>0.001f) return false;
    for(unsigned i=0;i<3;++i) if(p[i]<0 || p[i]>1.00001f) return false;
  }
  ++jobs;
  return true;
}

static void stats() {
  Serial.printf("PAIR ready=%u jobs=%u spatial_core=%u legacy_core=%u spatial_arena=%u legacy_arena=%u legacy_stack_free=%u internal_free=%u internal_largest=%u psram_free=%u psram_largest=%u spatial_arena_mode=%u legacy_sha=",
      ready&&enabled,jobs,ownerCore,workerCore,ready?unsigned(interpreter->arena_used_bytes()):0,
      enabled?unsigned(engine->arena_used_bytes()):0,worker?unsigned(uxTaskGetStackHighWaterMark(worker)):0,
      heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL),
      heap_caps_get_free_size(MALLOC_CAP_SPIRAM),heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM),modeArena);
  if(enabled) for(uint8_t v:kDigest) Serial.printf("%02x",v);
  Serial.println();
}
}

static bool inferTap(const float* f, uint32_t& elapsed) {
  float a[3],b[3];
  dual::Timing timing;
  if(!dual::infer(f,a,b,timing)) return false;
  elapsed=timing.wall;
  return session->submit(a,b);
}
