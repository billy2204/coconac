#pragma once
#include <ESPmDNS.h>
#include <NimBLEDevice.h>
#include "clock_probe.h"
#include <lwip/sockets.h>
#include <lwip/tcp.h>
#include <mbedtls/gcm.h>
#include "monitor_keys.h" // generated privately, excluded from source control

namespace stream_audio {
static httpd_handle_t http=nullptr;
static constexpr unsigned n=1600;
static int32_t slots[n];
static uint8_t payload[n*4+64];
static bool selfTest=false;
static uint32_t pairUs=0;
static std::atomic<bool> station{false};
static uint32_t offlineSince=0;
static mbedtls_gcm_context cipher;
// Commands are dispatched on CPU1, the sole owner of model/session state.
static std::atomic<unsigned> command{0}, requestedFruit{0};
static float diagnosticFeatures[800];
static char diagnosticReply[512];
static std::atomic<unsigned> quietPhase{0}; // 0 idle, 1 armed, 2 recording, 3 ready, 4 error
static uint32_t quietAt=0,quietDeadline=0;
static constexpr unsigned quietCount=15*16000;
static int32_t* quietPcm=nullptr;
static uint64_t quietFirst=0;
static bool quietValid=false, quietStation=false;
static uint32_t quietErrors=0,quietOverflows=0;
static wifi_power_t quietPower=WIFI_POWER_19_5dBm;
static wifi_power_t savedPower=WIFI_POWER_19_5dBm;
static bool savedPowerValid=false;
static void processCommand(){
  const auto op=command.load(std::memory_order_acquire);
  if(!op)return;
  const unsigned id=requestedFruit.load();
  if(quietPhase.load()<3 && quietPhase.load()!=0 && op!='q' && op!='D'){
    strcpy(diagnosticReply,"{\"ok\":0,\"error\":\"quiet_busy\"}");
  }else if(op=='Z'){
    const bool ok=live::state==live::State::Idle && microphone.active() &&
      microphone.sampleRate()==16000 && !ota::rebootAt.load() &&
      (!station || WiFi.status()==WL_CONNECTED);
    if(ok && !quietPcm)
      quietPcm=(int32_t*)heap_caps_malloc(quietCount*sizeof(int32_t),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    if(ok && quietPcm){
      quietStation=station.load();quietValid=false;quietAt=millis()+2000;
      quietPower=WiFi.getTxPower();
      quietPhase.store(1);
    }
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"ok\":%d,\"starts_in_ms\":2000,\"frames\":%u}",int(ok && quietPcm),quietCount);
  }else if(op=='q'){
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"phase\":%u,\"valid\":%d,\"first\":%llu,\"frames\":%u,\"errors\":%u,\"overflows\":%u}",quietPhase.load(),int(quietValid),(unsigned long long)quietFirst,quietValid?quietCount:0,quietErrors,quietOverflows);
  }else if(op=='W'||op=='X'){
    if(op=='W' && !savedPowerValid){savedPower=WiFi.getTxPower();savedPowerValid=true;}
    const bool ok=WiFi.setTxPower(op=='W'?WIFI_POWER_2dBm:savedPower);
    if(op=='X' && ok)savedPowerValid=false;
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"ok\":%d,\"tx_quarter_dbm\":%d}",int(ok),int(WiFi.getTxPower()));
  }else if(op=='b'||op=='a'){
    auto* adv=NimBLEDevice::getAdvertising();
    const bool ok=adv && (op=='b'?adv->stop():adv->start());
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"ok\":%d}",int(ok));
  }else if(op=='Y'){
    const bool ok=live::state==live::State::Idle;
    if(ok){
      buzzer_tone(1000,180);delay(200);
      buzzer_tone(2200,180);delay(200);
      buzzer_tone(1000,180);
    }
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"ok\":%d,\"beep_ms\":985}",int(ok));
  }else if(op=='K'||op=='J'){
    const unsigned rate=op=='K'?32000:48000;
    const bool ok=live::state==live::State::Idle && microphone.stop() &&
      microphone.start(false,false,false,rate);
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"ok\":%d,\"rate\":%u}",int(ok),rate);
  }else if(op=='F'){
    const unsigned bclk=coco_probe::clockHz(42);
    const unsigned ws=coco_probe::clockHz(40);
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"bclk_hz\":%u,\"ws_hz\":%u}",bclk,ws);
  }else if(op=='P'||op=='H'||op=='O'){
    const bool ok=live::state==live::State::Idle &&
      gpio_set_pull_mode(GPIO_NUM_41,op=='P'?GPIO_PULLDOWN_ONLY:op=='H'?GPIO_PULLUP_ONLY:GPIO_FLOATING)==ESP_OK;
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"ok\":%d}",int(ok));
  }else if(op=='D'){
    const auto s=microphone.stats();
    snprintf(diagnosticReply,sizeof diagnosticReply,
      "{\"samples\":%llu,\"sample_rate\":%u,\"errors\":%u,\"overflows\":%u,\"rms\":%.9g,\"dc\":%.9g,\"peak\":%.9g,\"live_error\":\"%s\",\"low_frequency\":%u}",
      (unsigned long long)s.samples,microphone.sampleRate(),s.read_errors,s.dma_overflows,s.rms,s.dc,s.peak,live::lastError,live::lastLowFrequency);
  }else if(op=='L' || op=='R' || op=='S' || op=='I'){
    const bool ok=live::state==live::State::Idle && microphone.stop() && microphone.start(op=='R',op=='S',op=='I');
    snprintf(diagnosticReply,sizeof diagnosticReply,"{\"ok\":%d,\"right\":%d}",int(ok),int(op=='R'));
  }else if(op=='T'){
    float a[3]={},b[3]={}; dual::Timing cost{};
    const bool ok=finite(diagnosticFeatures,800) && dual::infer(diagnosticFeatures,a,b,cost);
    snprintf(diagnosticReply,sizeof diagnosticReply,
      "{\"ok\":%d,\"spatial\":[%.9g,%.9g,%.9g],\"legacy\":[%.9g,%.9g,%.9g],\"wall_us\":%u}",
      int(ok),a[0],a[1],a[2],b[0],b[1],b[2],cost.wall);
  }else{
    bool valid=id && (op=='B' ? live::state==live::State::Idle :
      op=='M' ? live::state==live::State::Waiting && live::fruit==id :
      op=='E' ? live::state==live::State::Recording && live::fruit==id : op=='C');
    if(valid){
      if(op=='B' || op=='M')live::begin(id,op=='M');
      else if(op=='E')live::end(id);
      else live::cancel();
      if((op=='B'||op=='M') && live::state!=live::State::Recording)valid=false;
      if(op=='E' && live::lastError[0])valid=false;
    }
    const char* error=valid?"":live::lastError[0]?live::lastError:"live_state";
    auto result=session->result();
    if(valid && op=='E') {result.class_id=live::outcome.class_id;result.taps=live::outcome.taps;}
    snprintf(diagnosticReply,sizeof diagnosticReply,
      "{\"ok\":%d,\"id\":%u,\"state\":%u,\"class\":%d,\"taps\":%u,\"conflict\":%d,\"error\":\"%s\"}",
      int(valid),id,unsigned(live::state),result.class_id,result.taps,int(result.conflict),error);
  }
  command.store(0,std::memory_order_release);
}
static bool initCipher(){
  mbedtls_gcm_init(&cipher);
  return mbedtls_gcm_setkey(&cipher,MBEDTLS_CIPHER_ID_AES,monitorKey,256)==0;
}
static esp_err_t sendPacket(httpd_req_t *r,uint8_t *plain,size_t size) {
  esp_fill_random(payload,12);
  if(mbedtls_gcm_crypt_and_tag(&cipher,MBEDTLS_GCM_ENCRYPT,size,payload,12,
     nullptr,0,plain,payload+12,16,payload+12+size)) return ESP_FAIL;
  httpd_ws_frame_t f{};
  f.type=HTTPD_WS_TYPE_BINARY;
  f.payload=payload;
  f.len=size+28;
  return httpd_ws_send_frame(r,&f);
}
struct Session {uint8_t nonce[16];uint64_t cursor;bool auth;};
static esp_err_t socketHandler(httpd_req_t* r) {
  // Older IDF versions also invoke the handler on upgrade. IDF 5.5.5
  // dispatches only frames, so create the session on the first hello.
  if(r->method==HTTP_GET)
    return httpd_req_get_hdr_value_len(r,"Origin") ? ESP_FAIL : ESP_OK;
  auto s=static_cast<Session*>(r->sess_ctx);
  uint8_t msg[3216]={};
  httpd_ws_frame_t f{};
  f.payload=msg;
  if(httpd_ws_recv_frame(r,&f,sizeof msg)!=ESP_OK || f.type!=HTTPD_WS_TYPE_BINARY || !f.len)return ESP_FAIL;
  if(!s) {
    if(f.len!=1 || msg[0]!='?')return ESP_FAIL;
    s=static_cast<Session*>(calloc(1,sizeof(Session)));
    if(!s)return ESP_FAIL;
    const int noDelay=1;
    setsockopt(httpd_req_to_sockfd(r),IPPROTO_TCP,TCP_NODELAY,&noDelay,sizeof noDelay);
    r->sess_ctx=s;
    r->free_ctx=free;
    esp_fill_random(s->nonce,sizeof s->nonce);
    s->nonce[0]=0x43;
    uint8_t challenge[16];
    memcpy(challenge,s->nonce,sizeof challenge);
    challenge[0]=0x51;
    return sendPacket(r,challenge,sizeof challenge);
  }
  if(!s->auth){
    uint8_t proof[16];
    if(f.len!=44 || mbedtls_gcm_auth_decrypt(&cipher,16,msg,12,nullptr,0,msg+28,16,msg+12,proof)
       || memcmp(s->nonce,proof,16))return ESP_FAIL;
    s->auth=true;
    char info[384];
    int len=snprintf(info,sizeof info,
      "{\"version\":\"" COCO_VERSION "\",\"name\":\"" COCO_PRODUCT "\",\"release\":%u,\"device\":\"%012llx\",\"model\":\"Spatial8k + Legacy FP32\",\"pair\":%d,\"pair_us\":%u,\"oled\":%d,\"mic\":%d,\"slot\":\"%s\",\"ip\":\"%s\",\"heap\":%u,\"psram\":%u}",
      COCO_RELEASE,(unsigned long long)ESP.getEfuseMac(),int(selfTest),pairUs,
      int(g_oled_ready),int(microphone.active()),esp_ota_get_running_partition()->label,
      (station?WiFi.localIP():WiFi.softAPIP()).toString().c_str(),ESP.getFreeHeap(),ESP.getFreePsram());
    if(len<0 || size_t(len)>=sizeof info)return ESP_FAIL;
    return sendPacket(r,(uint8_t*)info,len);
  }
  if((f.len==1 && (msg[0]=='L'||msg[0]=='R'||msg[0]=='S'||msg[0]=='D'||msg[0]=='I'||msg[0]=='F'||msg[0]=='P'||msg[0]=='H'||msg[0]=='O'||msg[0]=='K'||msg[0]=='J'||msg[0]=='Y'||msg[0]=='W'||msg[0]=='X'||msg[0]=='b'||msg[0]=='a'||msg[0]=='Z'||msg[0]=='q')) || (f.len==3201 && msg[0]=='T') ||
     (f.len==5 && (msg[0]=='B'||msg[0]=='M'||msg[0]=='E'||msg[0]=='C'))){
    if(command.load())return ESP_FAIL;
    if(msg[0]=='T')memcpy(diagnosticFeatures,msg+1,sizeof diagnosticFeatures);
    else if(f.len==5){unsigned id=0;memcpy(&id,msg+1,4);requestedFruit.store(id);}
    command.store(msg[0],std::memory_order_release);
    const uint32_t start=millis();
    while(command.load(std::memory_order_acquire) && millis()-start<30000)delay(2);
    if(command.load())return ESP_FAIL;
    return sendPacket(r,(uint8_t*)diagnosticReply,strlen(diagnosticReply));
  }
  if(f.len==5 && msg[0]=='V'){
    unsigned offset=0;memcpy(&offset,msg+1,4);
    if(quietPhase.load()!=3 || !quietValid || offset>quietCount-n)return ESP_FAIL;
    static struct Historical {uint64_t pos;uint32_t errors,overflows;int32_t pcm[n];} archived;
    static_assert(sizeof(archived)==16+n*4);
    archived.pos=quietFirst+offset;archived.errors=quietErrors;archived.overflows=quietOverflows;
    for(unsigned i=0;i<n;++i)archived.pcm[i]=coco_audio::pcm24(quietPcm[offset+i]);
    return sendPacket(r,(uint8_t*)&archived,sizeof archived);
  }
  if(f.len!=1 || (msg[0]!='N' && msg[0]!='U') || !microphone.active())return ESP_FAIL;
  auto stat=microphone.stats();
  if(!s->cursor || s->cursor>stat.samples || stat.samples-s->cursor>30*n)
    s->cursor=stat.samples>=n?stat.samples-n:0;
  uint32_t t=millis();
  while(stat.samples<s->cursor+n && millis()-t<150) {delay(2);stat=microphone.stats();}
  if(stat.samples<s->cursor+n || !microphone.copyRange(s->cursor,n,slots))return ESP_FAIL;
  static struct Packet {uint64_t pos;uint32_t errors,overflows;int32_t pcm[n];} packet;
  static_assert(sizeof(Packet)==16+n*4);
  packet.pos=s->cursor;packet.errors=stat.read_errors;packet.overflows=stat.dma_overflows;
  for(unsigned i=0;i<n;++i)packet.pcm[i]=msg[0]=='U'?slots[i]:coco_audio::pcm24(slots[i]);
  s->cursor+=n;
  return sendPacket(r,(uint8_t*)&packet,sizeof packet);
}
static bool ap(){
  station=false;
  if(WiFi.getMode()==WIFI_STA)WiFi.disconnect(false,false);
  WiFi.mode(WIFI_AP);
  return WiFi.softAP("CoCo-Mic-78C8",monitorPass,6,false,2);
}
static std::atomic<uint32_t> restartAt{0};
static esp_err_t configure(httpd_req_t *r) {
  // Only while serving our private setup AP. No credentials in the firmware.
  uint8_t buf[128]={},plain[101]={};
  const size_t n=r->content_len;
  if(station || n<=30 || n>sizeof buf || !ota::readExact(r,buf,n,millis()) ||
     mbedtls_gcm_auth_decrypt(&cipher,n-28,buf,12,nullptr,0,buf+n-16,16,buf+12,plain) ||
     plain[0]!=0x57 || plain[1]<1 || plain[1]>32 || n-28<10u+plain[1] || n-28>65u+plain[1])
    return ota::reply(r,"403 Forbidden","Rejected");
  char name[33]={};
  memcpy(name,plain+2,plain[1]);
  Preferences cfg;
  bool ok=cfg.begin("coco-monitor",false) && cfg.putString("pass",(char*)plain+2+plain[1]) &&
          cfg.putString("ssid",name);
  cfg.end();
  if(!ok)return ota::reply(r,"500 Internal Server Error","Config failed");
  restartAt=millis()+1800;
  return ota::reply(r,"200 OK","SAVED");
}
static esp_err_t status(httpd_req_t *r) {
  char body[320];
  snprintf(body,sizeof body,"{\"version\":\"" COCO_VERSION "\",\"name\":\"" COCO_PRODUCT "\",\"release\":%u,\"pair\":%u,\"oled\":%u,\"mic\":%u,\"s3\":\"%012llx\",\"ip\":\"%s\",\"slot\":\"%s\"}",
    COCO_RELEASE,unsigned(selfTest),unsigned(g_oled_ready),unsigned(microphone.active()),
    (unsigned long long)ESP.getEfuseMac(),(station?WiFi.localIP():WiFi.softAPIP()).toString().c_str(),
    esp_ota_get_running_partition()->label);
  return ota::reply(r,"200 OK",body,"application/json");
}
static bool start(bool setupOnly=false){
  static bool cipherReady=false;
  if(cipherReady)mbedtls_gcm_free(&cipher);
  if(!initCipher())return false;
  cipherReady=true;
  // Let ordinary network allocations use PSRAM, keep DMA allocations internal.
  heap_caps_malloc_extmem_enable(512);
  WiFi.persistent(false);
  WiFi.setHostname("coco-mic-78c8");
  Preferences conf;
  String ssid,pass;
  if(conf.begin("coco-monitor",true)){
    ssid=conf.getString("ssid","");pass=conf.getString("pass","");conf.end();
  }
  if(!setupOnly && ssid.length()){
    WiFi.mode(WIFI_STA);
    WiFi.begin(ssid.c_str(),pass.c_str());
    station=true;offlineSince=millis();
  }else if(!ap())return false;
  WiFi.setSleep(false);
  httpd_config_t cfg=HTTPD_DEFAULT_CONFIG();
  cfg.core_id=0;cfg.stack_size=12288;cfg.server_port=8788;cfg.max_open_sockets=3;
  cfg.lru_purge_enable=true;cfg.recv_wait_timeout=3;cfg.send_wait_timeout=3;
  if(httpd_start(&http,&cfg)!=ESP_OK)return false;
  httpd_uri_t uri{};
  uri.uri="/monitor";uri.method=HTTP_GET;uri.handler=socketHandler;uri.is_websocket=true;
  if(httpd_register_uri_handler(http,&uri)!=ESP_OK)return false;
  uri={};uri.method=HTTP_GET;uri.uri="/device";uri.handler=status;
  if(httpd_register_uri_handler(http,&uri)!=ESP_OK)return false;
  uri.uri="/setup";uri.method=HTTP_POST;uri.handler=configure;
  if(httpd_register_uri_handler(http,&uri)!=ESP_OK)return false;
  uint8_t nonce[16];esp_fill_random(nonce,16);
  for(unsigned i=0;i<16;i++)snprintf(ota::token+2*i,3,"%02x",nonce[i]);
  uri.uri="/";uri.method=HTTP_GET;uri.handler=ota::page;
  if(httpd_register_uri_handler(http,&uri)!=ESP_OK)return false;
  uri.uri="/status";uri.handler=ota::status;
  if(httpd_register_uri_handler(http,&uri)!=ESP_OK)return false;
  uri.uri="/update";uri.method=HTTP_POST;uri.handler=ota::upload;
  return httpd_register_uri_handler(http,&uri)==ESP_OK;
}
static void tick(){
  static bool mdns=false;
  processCommand();
  if(quietPhase.load()==1 && int32_t(millis()-quietAt)>=0){
    auto* adv=NimBLEDevice::getAdvertising();
    if(adv)adv->stop();
    if(http){httpd_stop(http);http=nullptr;}
    if(mdns){MDNS.end();mdns=false;}
    if(!WiFi.mode(WIFI_OFF)){ESP.restart();return;}
    auto s=microphone.stats();
    quietFirst=s.samples;quietErrors=s.read_errors;quietOverflows=s.dma_overflows;
    quietDeadline=millis()+18000;
    quietPhase.store(2);
  }
  if(quietPhase.load()==2){
    auto s=microphone.stats();
    if(s.samples-quietFirst>=quietCount || int32_t(millis()-quietDeadline)>=0){
      quietValid=s.samples>=quietFirst+quietCount && s.read_errors==quietErrors &&
        s.dma_overflows==quietOverflows && microphone.copyRange(quietFirst,quietCount,quietPcm);
      quietErrors=s.read_errors;quietOverflows=s.dma_overflows;
      if(!start(!quietStation)){delay(500);ESP.restart();return;}
      WiFi.setTxPower(quietPower);
      auto* adv=NimBLEDevice::getAdvertising();
      if(adv)adv->start();
      quietPhase.store(quietValid?3:4);
    }
    return;
  }
  uint32_t due=restartAt.load()?restartAt.load():ota::rebootAt.load();
  if(due && int32_t(millis()-due)>=0) ESP.restart();
  if(!station) return;
  if(WiFi.status()==WL_CONNECTED) {
    offlineSince=0;
    if(!mdns)mdns=MDNS.begin("coco-mic-78c8");
  } else {
    if(!offlineSince)offlineSince=millis();
    if(millis()-offlineSince>25000)ap();
  }
}
}
