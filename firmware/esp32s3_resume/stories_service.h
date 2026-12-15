#pragma once
// Only enabled on a separate boot, so the microphone and measurement tasks
// cannot contend with inference. No credentials or prompts are persisted.
#include "stories.h"
#include "stories_vi.h"
#include "stories_page.h"
#include "knowledge.h"

namespace story {
static tiny::Context* context=nullptr;
static std::atomic<bool> busy{false};
static std::atomic<uint32_t> last{0};
static constexpr uint32_t marker=0x53544f52;
static bool running=false;

static esp_err_t page(httpd_req_t* req) {
  last=millis();
  return ota::reply(req,"200 OK",kStoriesPage,"text/html; charset=utf-8");
}
static esp_err_t generate(httpd_req_t* r) {
  char header[8]={};
  if(httpd_req_get_hdr_value_str(r,"X-CoCo-LM",header,sizeof header)!=ESP_OK || strcmp(header,"1"))
    return ota::reply(r,"403 Forbidden","Local client required");
  if(!r->content_len || r->content_len>tiny::WireLimit)
    return ota::reply(r,"400 Bad Request","Enter a short prompt");
  char prompt[tiny::WireLimit+1]={};
  if(!ota::readExact(r,(uint8_t*)prompt,r->content_len,millis()))
    return ota::reply(r,"408 Request Timeout","Timeout");
  uint64_t id=0;
  const char *input=prompt;
  bool force=prompt[0]=='K';
  if((force || prompt[0]=='C') && r->content_len>18 && prompt[17]==':') {
    for(int i=1;i<17;i++) {
      char digit=prompt[i];
      int v=(digit>='0' && digit<='9')?digit-'0':(digit>='a' && digit<='f')?digit-'a'+10:-1;
      if(v<0) return ota::reply(r,"400 Bad Request","Invalid conversation");
      id=id*16+v;
    }
    input+=18;
  } else if(!strncmp(prompt,"V:",2)) input+=2;
  if(!*input || strlen(input)>160) return ota::reply(r,"400 Bad Request","Invalid length");
  for(size_t i=0;i<r->content_len;i++) {
    unsigned char c=prompt[i];
    if(c<32 || c==127)
      return ota::reply(r,"400 Bad Request","Invalid character");
  }
  if(busy.exchange(true)) return ota::reply(r,"409 Conflict","Busy");
  httpd_resp_set_type(r,"text/plain; charset=utf-8");
  httpd_resp_set_hdr(r,"Cache-Control","no-store");
  httpd_resp_set_hdr(r,"Connection","close");
  int64_t start=esp_timer_get_time(), first=0;
  auto emit=[&](const char* piece) {
    if(!first) first=esp_timer_get_time();
    char line[64]; int size=snprintf(line,sizeof line,"T%s\n",piece);
    return httpd_resp_send_chunk(r,line,size)==ESP_OK;
  };
  int steps=0;
  auto pause=[&](){
    if(!first && ++steps%4==1) {
      char progress[32];
      int len=snprintf(progress,sizeof progress,"P%d\n",steps);
      httpd_resp_send_chunk(r,progress,len);
    }
    delay(1);
  };
  kb::Hit hit;
  kb::Mode mode=kb::search(input,id,force,hit);
  kb::lastClient=0;
  int n=0;
  if(mode==kb::Chat) {
    n=tiny::chat(*context,id,input,emit,pause);
  } else {
    // USB and HTTP share the same short UTF-8 frames.
    auto parts=[&](const char* text){
      while(*text) {
        size_t take=strnlen(text,56);
        while(take && (uint8_t(text[take])&0xc0)==0x80) --take;
        if(!take)return false;
        char part[57];memcpy(part,text,take);part[take]=0;
        if(!emit(part))return false;
        text+=take;
      }
      return true;
    };
    char lead[192]={};
    bool copy=mode!=kb::Unavailable &&
        kb::read(*context,input,hit,lead,sizeof lead,n,pause);
    bool sent=true;
    if(mode==kb::Found) {
      if(copy) sent=parts(lead) && parts(" ");
      if(sent)sent=parts(hit.text);
      char cite[92];
      int len=snprintf(cite,sizeof cite,"R%s #%u %s\n",kb::sources[hit.doc],
                       unsigned(hit.segment),copy?"copy":"extract");
      if(sent && httpd_resp_send_chunk(r,cite,len)==ESP_OK) {
        kb::lastClient=id;kb::lastScope=hit.scope;
      } else sent=false;
    } else {
      context->clear();
      sent=parts(mode==kb::Unavailable?"Kho tài liệu chưa sẵn sàng.":
          (copy && strstr(lead,"chưa tìm thấy"))?lead:"Chưa tìm thấy đoạn phù hợp trong kho.");
      if(sent)sent=httpd_resp_send_chunk(r,"R-\n",3)==ESP_OK;
    }
    if(!sent)n=-1;
  }
  int64_t end=esp_timer_get_time();
  if(n>=0) {
    char line[100];
    int size=snprintf(line,sizeof line,"D%d %u %u %d\n",n,unsigned((end-start)/1000),
                      first?unsigned((first-start)/1000):0,context->length);
    httpd_resp_send_chunk(r,line,size);
  }
  httpd_resp_send_chunk(r,nullptr,0);
  last=millis();busy=false;
  return ESP_FAIL;
}
static void identity() {
  Serial.printf("LM READY CoCo-Chat release=%u ssid=%s ip=192.168.4.1 cache=%u heap=%u psram=%u kb=%u\n",
    COCO_RELEASE,ota::ssid,unsigned(sizeof(tiny::Cache)),ESP.getFreeHeap(),ESP.getFreePsram(),kb::indexData?kbSize:0);
}
static bool start() {
  context=new(std::nothrow) tiny::Context{};
  if(!context) return false;
  context->cache=(tiny::Cache*)heap_caps_malloc(sizeof(tiny::Cache),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  context->model=(float*)heap_caps_aligned_alloc(16,sizeof(float)*tiny::N,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  if(!context->load()) return false;
  kb::mount();
  WiFi.persistent(false);
  if(!WiFi.mode(WIFI_AP)) return false;
  String pass=ota::passphrase();
  if(pass.length()!=20 || !WiFi.softAP(ota::ssid,pass.c_str(),6,false,2)) return false;
  httpd_config_t cfg=HTTPD_DEFAULT_CONFIG();
  cfg.stack_size=12288;
  cfg.core_id=0;
  cfg.recv_wait_timeout=4;
  cfg.send_wait_timeout=4;
  cfg.lru_purge_enable=true;
  httpd_handle_t server=nullptr;
  if(httpd_start(&server,&cfg)!=ESP_OK) return false;
  httpd_uri_t route={};
  route.uri="/"; route.method=HTTP_GET; route.handler=page;
  if(httpd_register_uri_handler(server,&route)!=ESP_OK) return false;
  route.uri="/generate"; route.method=HTTP_POST; route.handler=generate;
  if(httpd_register_uri_handler(server,&route)!=ESP_OK) return false;
  last=millis();running=true;identity();
  return true;
}
static void enter() {
  ota::nextMode=marker;
  Serial.flush();ESP.restart();
}
// A fixed-purpose USB client of the same HTTP endpoint used on Wi-Fi.
// Only the prompt can vary. Never forward browser-supplied paths or headers.
static bool local(const char *prompt) {
  size_t n=strlen(prompt);
  if(!n || n>tiny::WireLimit) return false;
  WiFiClient client;
  if(!client.connect(IPAddress(127,0,0,1),80,2000)) return false;
  client.printf("POST /generate HTTP/1.1\r\nHost: 192.168.4.1\r\nX-CoCo-LM: 1\r\nContent-Type: text/plain\r\nContent-Length: %u\r\nConnection: close\r\n\r\n%s",unsigned(n),prompt);
  uint32_t t=millis();
  // readStringUntil uses Stream's timeout in milliseconds.
  static_cast<Stream&>(client).setTimeout(8000);
  if(!client.readStringUntil('\n').startsWith("HTTP/1.1 200")) return false;
  while(millis()-t<15000) {
    String header=client.readStringUntil('\n');
    if(header=="\r") break;
    if(!header.length()) return false;
  }
  bool done=false;
  while(millis()-t<60000) {
    String sizeLine=client.readStringUntil('\n');
    unsigned len=strtoul(sizeLine.c_str(),nullptr,16);
    if(!len) return done;
    char buf[104];
    if(len+2>sizeof buf || client.readBytes(buf,len+2)!=len+2) return false;
    if(buf[0]=='D') done=true;
    Serial.write((const uint8_t*)buf,len);
  }
  return done;
}
static bool tick() {
  if(!running) return false;
  if(!busy.load() && (ota::button() || millis()-last.load()>1800000)) ota::restart(false);
  if(Serial.available()) {
    String line=Serial.readStringUntil('\n'); line.trim();
    if(line=="LM INFO" || line=="INFO") identity();
    else if(line=="LM STOP" && !busy.load()) ota::restart(false);
    else if(line.startsWith("LM GEN ")) {
      if(!local(line.c_str()+7)) Serial.println("ERR generate");
    } else Serial.println("ERR lm_mode");
  }
  delay(1);
  return true;
}
}
