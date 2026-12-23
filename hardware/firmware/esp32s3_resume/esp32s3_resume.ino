#include <Arduino.h>
#include <new>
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
#include "fruit_session.h"
#include "audio_input.h"
#include "ota_service.h"
#if COCO_BLE_OTA
#include "recovery.h"
#endif
using namespace coco_resume;
constexpr unsigned kArena=72*1024;
static tflite::MicroMutableOpResolver<14> resolver;
static tflite::MicroInterpreter* interpreter=nullptr;
static uint8_t *weights=nullptr,*arena=nullptr;
static RawWork* raw=nullptr;static MelWork* mel=nullptr;
static float *window=nullptr,*features=nullptr;static uint8_t* transport=nullptr;
static coco::FloatFruitSession* session=nullptr;
static coco_audio::I2SInput microphone;
static bool lastFeatureReady=false;
static bool ready=false;static unsigned modeWeight=1,modeArena=1;
static unsigned capabilities(unsigned mode){return (mode?MALLOC_CAP_SPIRAM:MALLOC_CAP_INTERNAL)|MALLOC_CAP_8BIT;}
static bool finite(const float* x,unsigned n){if(!x)return false;for(unsigned i=0;i<n;++i)if(!std::isfinite(x[i]))return false;return true;}
static uint32_t crc32(const uint8_t* p,unsigned n){uint32_t c=0xffffffff;for(unsigned i=0;i<n;++i){c^=p[i];for(unsigned j=0;j<8;++j)c=(c>>1)^((c&1)?0xedb88320:0);}return c^0xffffffff;}
static bool receive(unsigned bytes,uint32_t crc){
 lastFeatureReady=false;
 if(bytes>96000){Serial.println("ERR size");return false;}Serial.println("SEND");unsigned n=0;uint32_t begin=millis();
 while(n<bytes&&millis()-begin<15000){int available=Serial.available();if(available){unsigned take=std::min(unsigned(available),bytes-n);n+=Serial.readBytes(transport+n,take);if(n==bytes||n%512==0)Serial.printf("ACK %u\n",n);}else delay(1);}
 if(n!=bytes||crc32(transport,bytes)!=crc){Serial.printf("ERR transport_crc_or_timeout received=%u expected=%u crc=%08x expected_crc=%08x\n",n,bytes,crc32(transport,n),crc);return false;}return true;
}
static bool initialize(unsigned wm,unsigned am,unsigned fault=0){
 // The compressed build omits the second, uncompressed flash copy.
 if(wm==0){Serial.println("ERR memory_mode");return false;}
 ready=false;lastFeatureReady=false;if(kRawModelSize<1024){Serial.println("ERR placeholder_model");return false;}if(interpreter){delete interpreter;interpreter=nullptr;}heap_caps_free(weights);weights=nullptr;heap_caps_free(arena);arena=nullptr;
 session->begin(0);const uint8_t* modelData=nullptr;
 {
  weights=(uint8_t*)heap_caps_malloc(kRawModelSize,capabilities(wm==1?1:0));if(!weights){Serial.println("ERR weight_alloc");return false;}
  auto* d=(tinfl_decompressor*)heap_caps_malloc(sizeof(tinfl_decompressor),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);if(!d){Serial.println("ERR inflater_alloc");return false;}tinfl_init(d);size_t used=fault==2?kModelBlobSize/2:kModelBlobSize,written=kRawModelSize;auto result=tinfl_decompress(d,kModelBlob,&used,weights,weights,&written,TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);heap_caps_free(d);if(result!=TINFL_STATUS_DONE||used!=kModelBlobSize||written!=kRawModelSize){Serial.println("ERR decompress");return false;}modelData=weights;
 }
 uint8_t hash[32];mbedtls_sha256(modelData,kRawModelSize,hash,0);if(fault==1)hash[0]^=1;if(memcmp(hash,kModelSha,32)){Serial.println("ERR model_hash");return false;}
 arena=fault==3?nullptr:(uint8_t*)heap_caps_malloc(kArena,capabilities(am));if(!arena){Serial.println("ERR arena_alloc");return false;}
 auto* model=tflite::GetModel(modelData);if(model->version()!=TFLITE_SCHEMA_VERSION){Serial.println("ERR schema");return false;}
 interpreter=new(std::nothrow) tflite::MicroInterpreter(model,resolver,arena,kArena);if(!interpreter||interpreter->AllocateTensors()!=kTfLiteOk){Serial.println("ERR allocate_tensors");return false;}
 auto* in=interpreter->input(0);auto* out=interpreter->output(0);if(in->type!=kTfLiteFloat32||out->type!=kTfLiteFloat32||in->bytes!=3200||out->bytes!=12){Serial.println("ERR tensor_shape_type");return false;}
 modeWeight=wm;modeArena=am;ready=true;Serial.print("MODEL ");for(unsigned i=0;i<32;++i)Serial.printf("%02x",hash[i]);Serial.printf(" weight_mode=%u arena_mode=%u arena_used=%u arena_reserve=%u internal_free=%u psram_free=%u\n",wm,am,unsigned(interpreter->arena_used_bytes()),kArena,heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM));return true;
}
static bool invoke(const float* f,float scores[3],uint32_t& elapsed){
 if(!ready||!finite(f,800))return false;memcpy(interpreter->input(0)->data.f,f,3200);int64_t start=esp_timer_get_time();auto status=interpreter->Invoke();elapsed=uint32_t(esp_timer_get_time()-start);if(status!=kTfLiteOk)return false;memcpy(scores,interpreter->output(0)->data.f,12);if(!finite(scores,3))return false;float sum=0;for(unsigned c=0;c<3;++c){if(scores[c]<0||scores[c]>1.01f)return false;sum+=scores[c];}return sum>0;
}
static bool result(unsigned id,unsigned event,unsigned onset,const float* f,unsigned dsp){float p[3];uint32_t us;if(!invoke(f,p,us)){Serial.println("ERR inference");return false;}Serial.printf("RESULT id=%u event=%u onset=%u dsp_us=%u invoke_us=%u p=%.9g,%.9g,%.9g\n",id,event,onset,dsp,us,p[0],p[1],p[2]);return true;}
static void featureOutput(unsigned id,unsigned event,const float* f){Serial.printf("FEATURE id=%u event=%u crc=%08x bytes=3200\n",id,event,crc32((const uint8_t*)f,3200));Serial.write((const uint8_t*)f,3200);Serial.write(uint8_t(10));}
static void info(){auto* p=esp_ota_get_running_partition();Serial.printf("INFO protocol=COCO_F32_3 chip=%s rev=%d efuse_mac_raw=%012llx flash=%u psram=%u cpu=%u flash_mode_enum=%u app_partition=%u app_bytes=%u headroom=%u internal_free=%u psram_free=%u stack_free=%u battery=unknown mic=%s ready=%u\n",ESP.getChipModel(),ESP.getChipRevision(),(unsigned long long)ESP.getEfuseMac(),ESP.getFlashChipSize(),ESP.getPsramSize(),getCpuFrequencyMhz(),unsigned(ESP.getFlashChipMode()),p?unsigned(p->size):0,ESP.getSketchSize(),p?unsigned(p->size-ESP.getSketchSize()):0,heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),unsigned(uxTaskGetStackHighWaterMark(nullptr)),microphone.active()?"i2s_running":"i2s_configured_stopped",ready);}
static void micStats(){auto s=microphone.stats();Serial.printf("MICSTAT active=%u rate=16000 slot_bits=32 payload_bits=24 channel=left philips=1 bclk=42 ws=40 din=41 rx_core=0 dma_desc=6 dma_frames=240 samples=%llu retained=%u capacity=%u blocks=%u read_errors=%u dma_events=%u dma_bytes=%u dma_overflows=%u warmup_left=%u zeros=%u clips=%u rms=%.9g dc=%.9g peak=%.9g task_stack_free=%u\n",s.active,(unsigned long long)s.samples,s.retained,coco_audio::I2SInput::kCapacity,s.blocks,s.read_errors,s.dma_events,s.dma_bytes,s.dma_overflows,s.warmup_left,s.zero_samples,s.clipped,s.rms,s.dc,s.peak,s.task_stack_free);}
static void micRead(unsigned ms){
 if(ms<20||ms>30000){Serial.println("ERR mic_duration");return;}unsigned n=ms*16,bytes=n*4;int32_t* buffer=(int32_t*)heap_caps_malloc(bytes,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);if(!buffer){Serial.println("ERR mic_snapshot_alloc");return;}uint64_t first=0;
 if(!microphone.latest(n,buffer,first)){heap_caps_free(buffer);Serial.println("ERR mic_not_enough_samples");return;}
 Serial.printf("AUDIO format=s32le rate=16000 payload_bits=24 shift=8 frames=%u first=%llu bytes=%u crc=%08x\n",n,(unsigned long long)first,bytes,crc32((const uint8_t*)buffer,bytes));unsigned sent=0;uint32_t begin=millis();
 while(sent<bytes&&millis()-begin<15000){unsigned chunk=std::min(1024u,bytes-sent);size_t wrote=Serial.write(((const uint8_t*)buffer)+sent,chunk);sent+=wrote;if(!wrote)delay(1);}heap_caps_free(buffer);Serial.write(uint8_t(10));Serial.printf("AUDIO_DONE sent=%u expected=%u\n",sent,bytes);
}
static bool g_self_test_ok=false;
#include "panel.h"
#include "dual_engine.h"
#include "live_session.h"
#include "monitor.h"
#include "device_info.h"
#if COCO_MIC_ONLY
#include "local_recorder.h"
#else
#if COCO_WIFI_MONITOR
#include "stream_audio.h"
#endif
#if COCO_AUTO_TAP
#include "auto_tap.h"
#endif
#endif
void setup(){
#if COCO_BLE_OTA
 recovery::begin();
#endif
 size_t rx=Serial.setRxBufferSize(8192),tx=Serial.setTxBufferSize(8192);Serial.begin(115200);Serial.setTimeout(1000);delay(1800);setCpuFrequencyMhz(240);if(!rx||!tx){Serial.println("ERR usb_buffer_alloc");return;}
 if(ota::boot()){init_oled();oled_show_ota(ota::ssid);return;}
 init_battery_adc(); read_battery_status(); init_buzzer(); init_oled();
#if COCO_MIC_ONLY
 local_recorder::start();
#else
 raw=(RawWork*)heap_caps_malloc(sizeof(RawWork),capabilities(1));mel=(MelWork*)heap_caps_aligned_alloc(16,sizeof(MelWork),capabilities(0));window=(float*)heap_caps_malloc(12800,capabilities(1));features=(float*)heap_caps_malloc(3200,capabilities(1));transport=(uint8_t*)heap_caps_malloc(96000,capabilities(1));void* cache=heap_caps_malloc(sizeof(coco::FloatFruitSession),capabilities(1));if(!raw||!mel||!window||!features||!transport||!cache||!initDsp()){Serial.println("ERR startup_alloc_dsp");ota::confirm(false);return;}session=new(cache)coco::FloatFruitSession();
 resolver.AddMul();resolver.AddAdd();resolver.AddConv2D();resolver.AddDepthwiseConv2D();resolver.AddMaxPool2D();resolver.AddAveragePool2D();resolver.AddReshape();resolver.AddFullyConnected();resolver.AddSoftmax();resolver.AddMean();resolver.AddShape();resolver.AddStridedSlice();resolver.AddPack();resolver.AddRelu();
 // Wi-Fi is disabled, so put both FP32 tensor arenas in fast Internal SRAM!
 if(!initialize(1,0))Serial.println("SPATIAL_UNAVAILABLE");
 if(!dual::setupWorker())Serial.println("LEGACY_UNAVAILABLE");
 if(!microphone.start())Serial.println("MIC_UNAVAILABLE");
 {
  delay(900);
  auto stat=microphone.stats();
  bool ok=ready && dual::enabled && stat.active && stat.samples>0 &&
          !stat.read_errors && !stat.dma_overflows;
  memset(features,0,3200);
  dual::Timing cost{};
  float a[3],b[3];
  g_self_test_ok=ok && dual::infer(features,a,b,cost);
#if COCO_WIFI_MONITOR
  stream_audio::selfTest=g_self_test_ok;
  stream_audio::pairUs=cost.wall;
  bool wifi=stream_audio::start();
  if(!wifi)Serial.println("ERR monitor_wifi");
  bool ble=wifi && coco_info::start();
  if(!ble)Serial.println("ERR nrf_info");
  ota::confirm(stream_audio::selfTest && wifi && ble);
#else
  bool ble=coco_info::start();
  if(!ble)Serial.println("ERR nrf_info");
#if COCO_AUTO_TAP
  if(!auto_tap::begin()){g_self_test_ok=false;Serial.println("ERR auto_tap_alloc");}
#endif
  ota::confirm(g_self_test_ok && ble);
#if COCO_BLE_OTA
  if(g_self_test_ok && ble)coco_update::enable();
#endif
#endif
 }
 oled_show_boot_status(); buzzer_beep_boot();
#if COCO_AUTO_TAP
 auto_tap::fruit.resumeAt=microphone.stats().samples+8000;
#endif
 info();Serial.println("READY");
#endif
}
void loop(){
#if COCO_BLE_OTA
#if COCO_MIC_ONLY
 recovery::tick(coco_update::tx.state==coco_update::Idle);
#else
 recovery::tick(live::state==live::State::Idle && !auto_tap::fruit.count && !auto_tap::bufCount && coco_update::tx.state==coco_update::Idle);
#endif
#endif
#if COCO_MIC_ONLY
#if COCO_BATCH_UPLOAD && COCO_BLE_OTA
 if(mic_batch::otaMode){coco_update::tick(true);return;}
#endif
 if(!ota::tick(true))local_recorder::tick();
#else
 live::expire();
 if(ota::tick(live::state==live::State::Idle))return;
#if COCO_BLE_OTA
 if(coco_update::tick(live::state==live::State::Idle && !auto_tap::fruit.count && !auto_tap::bufCount))return;
 if(coco_update::testedBuzzer) {
  coco_update::testedBuzzer=false;
  auto_tap::fruit.resumeAt=std::max(auto_tap::fruit.resumeAt,microphone.stats().samples+auto_tap::kTapMute);
 }
#endif
 int language=coco_info::pendingLanguage.exchange(-1);
 if(language>=0)oled_language_changed(language);
#if COCO_WIFI_MONITOR
 stream_audio::tick();
#endif
#if COCO_AUTO_TAP
 auto_tap::tick();
#endif
 if(millis()-g_last_batt_ms>=5000) {
  g_last_batt_ms=millis(); read_battery_status(); coco_info::refresh();
 }
 if(!Serial.available()){delay(1);return;}String line=Serial.readStringUntil('\n');line.trim();unsigned id=0,n=0,crc=0,seq=0;
 live::expire();
#if COCO_AUTO_TAP
 if(line=="AUTO INFO"){
  Serial.printf("AUTO next=%u count=%u screen=%u result_id=%u class=%d supported=%u\n",
    auto_tap::fruit.id,auto_tap::fruit.count,unsigned(screen),
    screen==AutoScreen::Result?screenId:0,screen==AutoScreen::Result?screenClass:-1,auto_tap::fruit.supported);
  return;
 }
#endif
 if(line=="OTA INFO"){ota::identity();return;}
 if(line=="OTA START"){
#if COCO_WIFI_OTA
  if(live::state!=live::State::Idle){Serial.println("ERR live_busy");return;}
  Serial.println("OK OTA_RESTART");ota::restart(true);return;
#else
  Serial.println("ERR wifi_disabled");return;
#endif
 }
 if(line=="MONITOR INFO"){
  Serial.printf("COCO_MONITOR release=%u fp32=%d oled=%d rate=16000 bits=24 radio=%s\n",
                COCO_RELEASE,int(ready && dual::enabled),int(g_oled_ready),
#if COCO_WIFI_MONITOR
                "wifi"
#else
                "ble"
#endif
  );
  return;
 }
 if(line.startsWith("MONITOR ")){monitor::pull(line.substring(8));return;}
 if(line=="LANG:BI" || line=="LANG:VI" || line=="LANG:EN"){
  oled_language_changed(line=="LANG:VI"?COCO_LANG_VI:line=="LANG:EN"?COCO_LANG_EN:COCO_LANG_BI);
  Serial.printf("OK LANG %u\n",g_lang_mode);return;
 }
 if(line=="PAIRSTAT"){dual::stats();return;}
 if(line=="INFO"){info();return;}
 if(line=="MICSTAT"){micStats();return;}
 if(line=="CANCEL"){live::cancel();Serial.println("OK CANCEL");return;}
 if(line.startsWith("LIVE ")){
  if(!dual::enabled){Serial.println("ERR dual_unavailable");return;}
  if(!ready){Serial.println("ERR not_ready");return;}
  if(line.startsWith("LIVE BEGIN ") && live::parseId(line.c_str()+11,id))live::begin(id,false);
  else if(line.startsWith("LIVE MORE ") && live::parseId(line.c_str()+10,id))live::begin(id,true);
  else if(line.startsWith("LIVE END ") && live::parseId(line.c_str()+9,id))live::end(id);
  else Serial.println("ERR live_command");
  return;
 }
 if(live::state!=live::State::Idle){Serial.println("ERR live_busy");return;}
 if(line=="MIC START"){Serial.println(microphone.start()?"OK MIC_START":"ERR mic_start");return;}
 if(line=="MIC STOP"){Serial.println("ERR monitor_active");return;}
 if(sscanf(line.c_str(),"MIC READ %u",&n)==1){micRead(n);return;}
 if(line=="FAULT HASH"||line=="FAULT ZLIB"||line=="FAULT ALLOC"){if(!session){Serial.println("ERR startup_failed");return;}initialize(1,1,line=="FAULT HASH"?1:line=="FAULT ZLIB"?2:3);return;}
 if(line.startsWith("MEM ")){if(!session){Serial.println("ERR startup_failed");return;}unsigned w=0,a=0;if(sscanf(line.c_str(),"MEM %u %u",&w,&a)==2&&w<=2&&a<=1)initialize(w,a);else Serial.println("ERR memory_mode");return;}
 if(!ready){Serial.println("ERR not_ready");return;}
 if(sscanf(line.c_str(),"MIC BENCH %u",&n)==1&&n>=1&&n<=60){
  if(!lastFeatureReady){Serial.println("ERR mic_bench_needs_feature");return;}auto before=microphone.stats();uint64_t begin=esp_timer_get_time();unsigned sum=0;float scores[3]={};
  for(unsigned i=0;i<n;++i){uint32_t us;if(!invoke(features,scores,us)){Serial.println("ERR mic_bench_inference");return;}sum+=us;if(i%4==3)delay(1);}
  unsigned wall=esp_timer_get_time()-begin;auto after=microphone.stats();Serial.printf("MICBENCH n=%u invoke_us=%u wall_us=%u samples_before=%llu samples_after=%llu dma_overflows_before=%u dma_overflows_after=%u read_errors_before=%u read_errors_after=%u p=%.9g,%.9g,%.9g\n",n,sum,wall,(unsigned long long)before.samples,(unsigned long long)after.samples,before.dma_overflows,after.dma_overflows,before.read_errors,after.read_errors,scores[0],scores[1],scores[2]);return;
 }

 if(sscanf(line.c_str(),"PAIR %u %u %u %x",&id,&seq,&n,&crc)==4 && n==3200 && seq<=1) {
  if(!receive(n,crc))return;
  float a[3],b[3];dual::Timing cost{};
  if(!dual::infer((const float*)transport,a,b,cost,seq==1)){Serial.println("ERR dual_inference");return;}
  Serial.printf("PAIRRESULT id=%u parallel=%u spatial_us=%u legacy_us=%u wall_us=%u a=%.9g,%.9g,%.9g b=%.9g,%.9g,%.9g\n",
                id,seq,cost.spatial,cost.legacy,cost.wall,a[0],a[1],a[2],b[0],b[1],b[2]);
  return;
 }
 if(sscanf(line.c_str(),"PAIR_END %u",&id)==1) {
  if(!session->finish(id)){Serial.println("ERR finish");return;}
  int64_t start=esp_timer_get_time();
  unsigned processed=0;
  while(session->next()){
   uint32_t wall;
   if(!inferTap(session->next(),wall)){session->fail();Serial.println("ERR dual_inference");return;}
   ++processed; delay(1);
  }
  auto r=session->result();
  Serial.printf("PAIRED id=%u taps=%u new=%u class=%d conflict=%u agreement=%.4f total_us=%u p=%.9g,%.9g,%.9g\n",
                id,r.taps,processed,r.class_id,r.conflict,r.agreement,unsigned(esp_timer_get_time()-start),r.scores[0],r.scores[1],r.scores[2]);
  return;
 }
 if(sscanf(line.c_str(),"TAPCHECK %u %u %x",&id,&n,&crc)==3&&n>=12800&&n<=96000&&n%2==0){
  if(receive(n,crc))live::check(n/2);
  return;
 }
 if(sscanf(line.c_str(),"FEAT %u %u %x",&id,&n,&crc)==3&&n==3200){if(receive(n,crc)){if(!finite((float*)transport,800)){Serial.println("ERR inference");return;}memcpy(features,transport,3200);lastFeatureReady=true;result(id,0,0,features,0);}return;}
 if(sscanf(line.c_str(),"CUT %u %u %x",&id,&n,&crc)==3&&n==12800){if(!receive(n,crc))return;int64_t start=esp_timer_get_time();if(!logMel((float*)transport,features,*mel)){Serial.println("ERR cut_signal");return;}unsigned ds=esp_timer_get_time()-start;featureOutput(id,0,features);result(id,0,0,features,ds);return;}
 if(sscanf(line.c_str(),"RAW %u %u %x",&id,&n,&crc)==3&&n>=160&&n<=96000&&n%2==0){if(!receive(n,crc))return;unsigned onsets[4];int64_t start=esp_timer_get_time();unsigned count=detect((int16_t*)transport,n/2,onsets,*raw);unsigned detection=esp_timer_get_time()-start;if(!count){Serial.println("ERR no_signal");return;}for(unsigned i=0;i<count;++i){start=esp_timer_get_time();if(!cut(*raw,n/2,onsets[i],window)||!logMel(window,features,*mel)){Serial.println("ERR raw_dsp");return;}unsigned ds=esp_timer_get_time()-start;featureOutput(id,i,features);if(!result(id,i,onsets[i],features,ds+detection))return;}Serial.printf("DONE id=%u events=%u detect_us=%u\n",id,count,detection);return;}
 if(sscanf(line.c_str(),"BEGIN_TEST %u",&id)==1){coco::FruitPolicy policy;policy.min_taps=3;session=new(session)coco::FloatFruitSession(policy);session->begin(id);Serial.println("OK BEGIN_TEST min_taps=3 fixture_only");return;}
 if(sscanf(line.c_str(),"BEGIN %u",&id)==1){session=new(session)coco::FloatFruitSession();session->begin(id);Serial.println("OK BEGIN");return;}
 if(sscanf(line.c_str(),"WAVEADD %u %u %u %x",&id,&seq,&n,&crc)==4&&n==12800){if(!receive(n,crc))return;int64_t start=esp_timer_get_time();if(!logMel((float*)transport,features,*mel)){Serial.println("ERR cut_signal");return;}unsigned us=esp_timer_get_time()-start;if(!session->enqueue(id,seq,features,true)){Serial.println("ERR enqueue");return;}Serial.printf("QUEUED id=%u seq=%u dsp_us=%u\n",id,seq,us);return;}
 if(sscanf(line.c_str(),"ADD %u %u %u %x",&id,&seq,&n,&crc)==4&&n==3200){if(receive(n,crc)){bool valid=finite((float*)transport,800);Serial.println(session->enqueue(id,seq,(float*)transport,valid)?"OK ADD":"ERR enqueue");}return;}
 if(sscanf(line.c_str(),"END %u",&id)==1){if(!session->finish(id)){Serial.println("ERR finish");return;}unsigned infer=0;int64_t start=esp_timer_get_time();while(session->next()){float p[3];uint32_t us;if(!invoke(session->next(),p,us)||!session->submit(p)){session->fail();Serial.println("ERR session_inference");return;}infer+=us;}auto r=session->result();Serial.printf("FRUIT id=%u state=%s class=%d taps=%u agreement=%.9g p=%.9g,%.9g,%.9g invoke_us=%u total_us=%u\n",id,r.state==coco::FruitState::Accepted?"accepted":"uncertain",r.class_id,r.taps,r.agreement,r.scores[0],r.scores[1],r.scores[2],infer,unsigned(esp_timer_get_time()-start));return;}
 if(sscanf(line.c_str(),"RESUME %u",&id)==1){Serial.println(session->resume(id)?"OK RESUME":"ERR resume");return;}
 Serial.println("ERR command");
#endif
}
