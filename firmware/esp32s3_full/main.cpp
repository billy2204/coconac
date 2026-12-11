#include <Arduino.h>
#include <algorithm>
#include <cmath>
#include <memory>
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "esp_partition.h"
#include "esp_ota_ops.h"
#include "esp_mac.h"
#include "miniz.h"
#include "mbedtls/sha256.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "assets.h"
#include "frontend.h"
#include "fruit_session.h"
using Buffer=std::unique_ptr<uint8_t,decltype(&heap_caps_free)>;
using namespace coco_full;
constexpr unsigned kArena=65536;
struct Record {uint32_t fruit,label,samples,onset;};
struct Store {
 const esp_partition_t* part=nullptr;uint32_t offsets[55]{};Record records[54]{};
 bool read(unsigned off,void* out,unsigned len)const{return part&&off<=kFixtureSize&&len<=kFixtureSize-off&&esp_partition_read(part,off,out,len)==ESP_OK;}
 bool open(){
  part=esp_partition_find_first(ESP_PARTITION_TYPE_DATA,static_cast<esp_partition_subtype_t>(0x40),"pcmdata");if(!part)return false;
  uint8_t h[32];if(!read(0,h,32)||memcmp(h,"COCOF01",7)!=0)return false;
  uint32_t fields[6];memcpy(fields,h+8,24);
  if(fields[0]!=1||fields[1]!=54||fields[2]!=kFixtureSize||fields[3]!=252||part->size<kFixtureSize)return false;
  if(!read(32,offsets,sizeof(offsets)))return false;
  for(unsigned i=0;i<54;++i){
   if(offsets[i]<252||offsets[i+1]<offsets[i]||!read(offsets[i],&records[i],16))return false;
   if(records[i].samples<80||records[i].samples>48000||records[i].label>2)return false;
   if(offsets[i+1]-offsets[i] != 16+2*records[i].samples+6400+9600+36)return false;
  }
  return offsets[54]==kFixtureSize;
 }
 unsigned featureOffset(unsigned i)const{return offsets[i]+16+2*records[i].samples+6400;}
 bool feature(unsigned i,unsigned which,float* out)const{return i<54&&which<3&&read(featureOffset(i)+3200*which,out,3200);}
 bool prob(unsigned i,unsigned which,float* out)const{return i<54&&which<3&&read(featureOffset(i)+9600+12*which,out,12);}
};
Store store;
class FixtureSource final:public AudioSource {
 unsigned index_;bool cut_;
 public:FixtureSource(unsigned index,bool cut):index_(index),cut_(cut){}
 bool read(int16_t* out,unsigned capacity,unsigned& n)override{
  if(index_>=54)return false;n=cut_?3200:store.records[index_].samples;if(n>capacity)return false;
  unsigned off=store.offsets[index_]+16+(cut_?2*store.records[index_].samples:0);
  return store.read(off,out,2*n);
 }
 const char*description()const override{return "PARTITION_PCM16_FIXTURE";}
};
Buffer modelPsram(nullptr,heap_caps_free);
std::unique_ptr<DspWork,decltype(&heap_caps_free)> dsp(nullptr,heap_caps_free);
std::unique_ptr<int16_t,decltype(&heap_caps_free)> pcm(nullptr,heap_caps_free);
alignas(16) float features[800],reference[800];
bool healthy=false;
std::unique_ptr<coco::FloatFruitSession> interrupted;
void hexDigest(const uint8_t*d,char*out){for(int i=0;i<32;++i)snprintf(out+2*i,3,"%02x",d[i]);}
bool hashModel(const uint8_t* b,const char* expected,bool print=false){uint8_t d[32];char hex[65];if(mbedtls_sha256(b,kModelSize,d,0)!=0)return false;hexDigest(d,hex);if(print)Serial.printf("MODEL_SHA256 %s\n",hex);return strcmp(hex,expected)==0;}
bool hashFixtures(){
 Buffer chunk(static_cast<uint8_t*>(heap_caps_malloc(4096,MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),heap_caps_free);if(!chunk)return false;
 mbedtls_sha256_context ctx;mbedtls_sha256_init(&ctx);bool ok=mbedtls_sha256_starts(&ctx,0)==0;
 for(unsigned pos=0;ok&&pos<kFixtureSize;pos+=4096){unsigned n=std::min(4096u,kFixtureSize-pos);ok=store.read(pos,chunk.get(),n)&&mbedtls_sha256_update(&ctx,chunk.get(),n)==0;}
 uint8_t digest[32];char hex[65];if(ok)ok=mbedtls_sha256_finish(&ctx,digest)==0;mbedtls_sha256_free(&ctx);if(!ok)return false;
 hexDigest(digest,hex);Serial.printf("FIXTURE_SHA256 %s bytes=%u\n",hex,kFixtureSize);return strcmp(hex,kFixtureSha)==0;
}
struct Engine {
 Buffer arena{nullptr,heap_caps_free};
 tflite::MicroMutableOpResolver<13> resolver;
 std::unique_ptr<tflite::MicroInterpreter> it;
 bool open(const uint8_t* model,uint32_t caps){
  arena.reset(static_cast<uint8_t*>(heap_caps_malloc(kArena,caps)));if(!arena)return false;
  resolver.AddMul();resolver.AddAdd();resolver.AddConv2D();resolver.AddMaxPool2D();resolver.AddAveragePool2D();resolver.AddShape();resolver.AddStridedSlice();resolver.AddPack();resolver.AddReshape();resolver.AddFullyConnected();resolver.AddSoftmax();resolver.AddMean();resolver.AddDequantize();
  const auto* m=tflite::GetModel(model);if(m->version()!=TFLITE_SCHEMA_VERSION)return false;
  it.reset(new(std::nothrow)tflite::MicroInterpreter(m,resolver,arena.get(),kArena));
  if(!it||it->AllocateTensors()!=kTfLiteOk)return false;
  return it->input(0)->type==kTfLiteFloat32&&it->output(0)->type==kTfLiteFloat32&&it->input(0)->bytes==3200&&it->output(0)->bytes==12;
 }
 bool invoke(const float* input,float* output,uint32_t& us){
  for(unsigned k=0;k<800;++k)if(!std::isfinite(input[k]))return false;
  memcpy(it->input(0)->data.f,input,3200);int64_t start=esp_timer_get_time();
  auto status=it->Invoke();us=uint32_t(esp_timer_get_time()-start);if(status!=kTfLiteOk)return false;
  for(int c=0;c<3;++c){output[c]=it->output(0)->data.f[c];if(!std::isfinite(output[c]))return false;}return true;
 }
};
int argmax(const float*x){int k=0;for(int c=1;c<3;++c)if(x[c]>x[k])k=c;return k;}
float error(const float*a,const float*b,unsigned n){float e=0;for(unsigned k=0;k<n;++k)e=std::max(e,std::abs(a[k]-b[k]));return e;}
void budget(const char* label,Engine* e=nullptr){Serial.printf("BUDGET label=%s internal_free=%u internal_min=%u internal_largest=%u psram_free=%u psram_min=%u stack_hwm_units=%u stack_type_bytes=%u arena_used=%u\n",label,heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),heap_caps_get_minimum_free_size(MALLOC_CAP_SPIRAM),unsigned(uxTaskGetStackHighWaterMark(nullptr)),unsigned(sizeof(StackType_t)),e?unsigned(e->it->arena_used_bytes()):0);}
bool baseline(){
 Engine e;if(!e.open(modelPsram.get(),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)){Serial.println("FAIL baseline_allocate");return false;}
 unsigned failures=0,labels=0;float maxErr=0;
 for(unsigned i=0;i<54;++i){float output[3],expected[3];uint32_t us=0;
  if(!store.feature(i,0,features)||!store.prob(i,0,expected)||!e.invoke(features,output,us)){++failures;continue;}
  float delta=error(output,expected,3);maxErr=std::max(maxErr,delta);if(delta>1e-4f)++failures;if(argmax(output)!=argmax(expected))++labels;
 }
 Serial.printf("BASELINE n=54 failures=%u class_changes=%u max_score_error=%.9f model_float32=1\n",failures,labels,maxErr);budget("baseline",&e);return failures==0&&labels==0;
}
void matrix(){
 const char* names[3]={"flash","psram","internal"};
 for(unsigned m=0;m<3;++m){
  Buffer internal(nullptr,heap_caps_free);const uint8_t* weights=m==0?kModelRaw:modelPsram.get();
  if(m==2){internal.reset(static_cast<uint8_t*>(heap_caps_malloc(kModelSize,MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)));if(!internal){Serial.println("FAIL matrix_model_internal");continue;}memcpy(internal.get(),kModelRaw,kModelSize);weights=internal.get();}
  if(!hashModel(weights,kModelSha)){Serial.println("FAIL matrix_model_hash");continue;}
  for(unsigned a=0;a<2;++a){
   Engine e;uint32_t caps=(a?MALLOC_CAP_SPIRAM:MALLOC_CAP_INTERNAL)|MALLOC_CAP_8BIT;
   if(!e.open(weights,caps)){Serial.printf("FAIL matrix_allocate model=%s arena=%u\n",names[m],a);continue;}
   uint32_t times[30],us;float out[3],expected[3];store.feature(0,0,features);store.prob(0,0,expected);e.invoke(features,out,us);unsigned bad=0;float maxErr=0;
   for(unsigned k=0;k<30;++k){if(!e.invoke(features,out,times[k]))++bad;float delta=error(out,expected,3);maxErr=std::max(maxErr,delta);if(delta>1e-4f||argmax(out)!=argmax(expected))++bad;}
   std::sort(times,times+30);
   Serial.printf("MATRIX model=%s arena=%s n=30 median_us=%u p95_us=%u max_us=%u arena_used=%u free_internal=%u free_psram=%u max_score_error=%.9f failures=%u\n",names[m],a?"psram":"internal",times[15],times[28],times[29],unsigned(e.it->arena_used_bytes()),heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),maxErr,bad);budget("matrix",&e);
  }
 }
 Serial.println("MATRIX_DONE");
}
bool compute(unsigned i,bool cut,unsigned& onset,uint32_t& dsptime){
 unsigned n=0;FixtureSource source(i,cut);if(!source.read(pcm.get(),48000,n))return false;
 int64_t start=esp_timer_get_time();bool ok=cut?cutFeatures(pcm.get(),features,*dsp):portableFeatures(pcm.get(),n,features,onset,*dsp);dsptime=uint32_t(esp_timer_get_time()-start);return ok;
}
void pipeline(){
 Engine e;if(!e.open(modelPsram.get(),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)){Serial.println("FAIL pipeline_allocate");return;}
 for(unsigned layer=1;layer<=2;++layer){
  unsigned failed=0,classPc=0,classBase=0,onsets=0;float maxF=0,maxS=0;uint64_t dspTotal=0,invokeTotal=0;double sumF=0;
  for(unsigned i=0;i<54;++i){unsigned onset=0;uint32_t dspUs=0,invokeUs=0;float out[3],pc[3],base[3];
   if(!compute(i,layer==1,onset,dspUs)||!store.feature(i,layer,reference)||!store.prob(i,layer,pc)||!store.prob(i,0,base)||!e.invoke(features,out,invokeUs)){++failed;continue;}
   float fd=error(features,reference,800),sd=error(out,pc,3);maxF=std::max(maxF,fd);maxS=std::max(maxS,sd);for(unsigned k=0;k<800;++k)sumF+=std::abs(features[k]-reference[k]);
   classPc+=argmax(out)!=argmax(pc);classBase+=argmax(out)!=argmax(base);onsets+=layer==2&&onset!=store.records[i].onset;dspTotal+=dspUs;invokeTotal+=invokeUs;
   Serial.printf("PIPE_VECTOR layer=%u index=%u fruit=%u samples=%u onset=%u expected_onset=%u feature_max=%.9f score_max=%.9f pred=%d pc_pred=%d baseline_pred=%d dsp_us=%u invoke_us=%u\n",layer,i,store.records[i].fruit,store.records[i].samples,onset,store.records[i].onset,fd,sd,argmax(out),argmax(pc),argmax(base),dspUs,invokeUs);
  }
  Serial.printf("PIPE_SUMMARY layer=%u n=54 failures=%u pc_class_changes=%u baseline_class_changes=%u onset_changes=%u feature_max=%.9f feature_mae=%.9f score_max=%.9f dsp_mean_us=%u invoke_mean_us=%u\n",layer,failed,classPc,classBase,onsets,maxF,sumF/(54*800),maxS,unsigned(dspTotal/54),unsigned(invokeTotal/54));
 }
 budget("pipeline",&e);Serial.println("PIPELINE_DONE");
}
void sessions(){
 Engine e;if(!e.open(modelPsram.get(),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)){Serial.println("FAIL sessions_allocate");return;}
 for(unsigned first=0;first<54;++first){
  unsigned fruit=store.records[first].fruit;bool seen=false;for(unsigned j=0;j<first;++j)if(store.records[j].fruit==fruit)seen=true;if(seen)continue;
  coco::FruitPolicy policy;policy.min_taps=3;auto session=std::make_unique<coco::FloatFruitSession>(policy);session->begin(fruit);
  unsigned seq=0;uint64_t dspUs=0,invokeUs=0;bool ok=true;
  for(unsigned j=first;j<54;++j)if(store.records[j].fruit==fruit){unsigned onset=0;uint32_t elapsed=0;if(!compute(j,false,onset,elapsed)||!session->enqueue(fruit,++seq,features,true)){ok=false;break;}dspUs+=elapsed;}
  if(!session->finish(fruit))ok=false;
  while(ok&&session->next()){float out[3];uint32_t us=0;ok=e.invoke(session->next(),out,us)&&session->submit(out);invokeUs+=us;}
  if(!ok)session->fail();int64_t start=esp_timer_get_time();auto result=session->result();uint32_t aggregateUs=uint32_t(esp_timer_get_time()-start);
  Serial.printf("FRUIT_SESSION fruit=%u min_taps=3 distinct_recordings=%u processed=%u accepted=%d class=%d label=%u score=%.8f,%.8f,%.8f agreement=%.6f dsp_us=%u invoke_us=%u aggregate_us=%u fault=%d\n",fruit,seq,result.taps,result.state==coco::FruitState::Accepted,result.class_id,store.records[first].label,result.scores[0],result.scores[1],result.scores[2],result.agreement,unsigned(dspUs),unsigned(invokeUs),aggregateUs,!ok);
 }
 // 5/7 distinct recordings from mixed fruits: timing workload only, no session label.
 for(unsigned n:{5u,7u}){uint64_t ds=0,iv=0;float sums[3]={};int64_t start=esp_timer_get_time();bool ok=true;
  for(unsigned i=0;i<n;++i){unsigned onset=0;uint32_t d=0,v=0;float out[3];if(!compute(i,false,onset,d)||!e.invoke(features,out,v)){ok=false;break;}ds+=d;iv+=v;for(int c=0;c<3;++c)sums[c]+=out[c];}
  int64_t agg=esp_timer_get_time();for(float&x:sums)x/=n;volatile float aggregateChecksum=sums[0]+sums[1]+sums[2];uint32_t aggregate=uint32_t(esp_timer_get_time()-agg);
  Serial.printf("WORKLOAD windows=%u unique_records=%u mixed_fruits=1 label_emitted=0 dsp_us=%u invoke_us=%u aggregate_us=%u total_us=%u ok=%d aggregate_checksum=%.8f\n",n,n,unsigned(ds),unsigned(iv),aggregate,unsigned(esp_timer_get_time()-start),ok,double(aggregateChecksum));
 }
 budget("sessions",&e);Serial.println("SESSIONS_DONE");
}
void faults(){
 char bad[65];memset(bad,'0',64);bad[64]=0;bool hashRejected=!hashModel(modelPsram.get(),bad);
 Buffer out(static_cast<uint8_t*>(heap_caps_malloc(kModelSize,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 if(!out){Serial.println("FAIL fault_test_alloc");return;}
 uint8_t corrupt[8]={};size_t input=8,output=kModelSize;
 auto inflater=std::unique_ptr<tinfl_decompressor>(new tinfl_decompressor());tinfl_init(inflater.get());
 auto status=tinfl_decompress(inflater.get(),corrupt,&input,out.get(),out.get(),&output,TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
 bool decompressRejected=status!=TINFL_STATUS_DONE;
 auto allocationGuard=[](bool injectedFailure){Buffer b(injectedFailure?nullptr:static_cast<uint8_t*>(heap_caps_malloc(16,MALLOC_CAP_INTERNAL)),heap_caps_free);return bool(b);};
 bool allocationRejected=!allocationGuard(true);
 auto s=std::make_unique<coco::FloatFruitSession>();s->begin(1);bool queued=true;for(unsigned i=0;i<7;++i)queued=queued&&s->enqueue(1,i,features,true);
 bool fullRejected=!s->enqueue(1,8,features,true);s->finish(1);float invalid[3]={NAN,0,0};bool finiteRejected=!s->submit(invalid);s->fail();bool noLabel=s->result().class_id==-1;
 Serial.printf("FAULTS hash_rejected=%d decompress_rejected=%d allocation_injection_rejected=%d queue_fill_ok=%d overflow_rejected=%d nonfinite_rejected=%d label_after_failure=%d injection_not_hardware_oom=1\n",hashRejected,decompressRejected,allocationRejected,queued,fullRejected,finiteRejected,!noLabel);Serial.println("FAULTS_DONE");
}
void setup(){
 Serial.begin(115200);delay(2500);setCpuFrequencyMhz(240);
 uint8_t mac[6];char macText[18];esp_efuse_mac_get_default(mac);
 snprintf(macText,sizeof(macText),"%02x:%02x:%02x:%02x:%02x:%02x",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);
 const uint8_t expectedMac[6]={0xa4,0xcb,0x8f,0xe4,0x78,0xc8};
 if(memcmp(mac,expectedMac,6)){Serial.printf("FAIL wrong_chip mac=%s\n",macText);return;}
 const esp_partition_t* running=esp_ota_get_running_partition();unsigned sketch=ESP.getSketchSize();
 Serial.printf("FULL_BOOT chip=%s rev=%d mac=%s flash=%u flash_speed=%u psram=%u cpu=%u app_partition=%u app_offset=%u app_bytes=%u slot_headroom=%u\n",ESP.getChipModel(),ESP.getChipRevision(),macText,ESP.getFlashChipSize(),ESP.getFlashChipSpeed(),ESP.getPsramSize(),getCpuFrequencyMhz(),running?running->size:0,running?running->address:0,sketch,running?running->size-sketch:0);
 Serial.printf("BOOT_SESSION count=0 pending=0 I2S=SKIPPED_NO_PINS sizeof_DspWork=%u\n",unsigned(sizeof(DspWork)));
 if(ESP.getFlashChipSize()!=16777216||ESP.getPsramSize()!=8388608||!store.open()||!hashFixtures()){Serial.println("FAIL boot_config_or_fixtures");return;}
 modelPsram.reset(static_cast<uint8_t*>(heap_caps_malloc(kModelSize,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)));
 if(!modelPsram){Serial.println("FAIL model_allocate");return;}
 {auto state=std::unique_ptr<tinfl_decompressor>(new(std::nothrow)tinfl_decompressor());if(!state){Serial.println("FAIL inflater_allocate");return;}tinfl_init(state.get());size_t in=kPackedSize,out=kModelSize;
 auto status=tinfl_decompress(state.get(),kModelPacked,&in,modelPsram.get(),modelPsram.get(),&out,TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
 if(status!=TINFL_STATUS_DONE||out!=kModelSize||in!=kPackedSize||!hashModel(modelPsram.get(),kModelSha,true)){Serial.println("FAIL model_decompress_or_hash");return;}}
 dsp.reset(static_cast<DspWork*>(heap_caps_malloc(sizeof(DspWork),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)));pcm.reset(static_cast<int16_t*>(heap_caps_malloc(96000,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)));
 if(!dsp||!pcm){Serial.println("FAIL workspace_allocate");return;}
 if(!baseline()){Serial.println("FAIL baseline_verification");return;}healthy=true;budget("ready");Serial.println("READY commands=M_matrix C_pipeline S_sessions F_faults R_begin_midreset T_status");
}
void loop(){
 if(Serial.available()){char c=Serial.read();if(!healthy){Serial.println("FAIL not_ready");return;}
  if(c=='M')matrix();else if(c=='C')pipeline();else if(c=='S')sessions();else if(c=='F')faults();
  else if(c=='R'){interrupted.reset(new coco::FloatFruitSession());interrupted->begin(999);interrupted->enqueue(999,1,features,true);Serial.println("MIDRESET pending=1 accepted=0");}
  else if(c=='T')Serial.printf("RESET_STATUS pending=%d count=%u label_emitted=0\n",bool(interrupted),interrupted?interrupted->count():0);
 }
 delay(5);
}
