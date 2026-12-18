#pragma once
#include "ota_release.h"
#if COCO_WIFI_OTA || COCO_BLE_OTA
#include <mbedtls/pk.h>
#include "ota_public.h"
#ifndef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
#error "CoCo needs bootloader rollback support"
#endif
// Delay confirmation until the selected profile passes its startup checks.
extern "C" bool verifyRollbackLater() { return true; }

namespace ota {
static uint32_t le32(const uint8_t* b) {
  uint32_t v;
  memcpy(&v,b,4);
  return v;
}
static bool trusted(const uint8_t* h) {
  if(memcmp(h,"COCOS3V1",8) || h[48]<8 || h[48]>72) return false;
  for(unsigned i=49+h[48];i<128;++i) if(h[i]) return false;
  uint8_t d[32];
  if(mbedtls_sha256(h,48,d,0)) return false;
  mbedtls_pk_context pk;
  mbedtls_pk_init(&pk);
  bool ok=mbedtls_pk_parse_public_key(&pk,kOtaKey,sizeof(kOtaKey))==0 &&
          mbedtls_pk_verify(&pk,MBEDTLS_MD_SHA256,d,sizeof(d),h+49,h[48])==0;
  mbedtls_pk_free(&pk);
  return ok;
}
}
#endif
#if !COCO_WIFI_OTA
#include "esp_ota_ops.h"
#define COCO_STR1(x) #x
#define COCO_STR(x) COCO_STR1(x)
namespace ota {
#if COCO_BLE_OTA
constexpr char version[]="COCO-S3-OTA:" COCO_STR(COCO_RELEASE);
#else
constexpr char version[]="COCO-S3-BLE:" COCO_STR(COCO_RELEASE);
#endif
static char ssid[32]="BLE-ONLY";
static bool active=false;
static bool shortPress=false;
static bool pending() {
  esp_ota_img_states_t s;
  return esp_ota_get_state_partition(esp_ota_get_running_partition(),&s)==ESP_OK &&
         s==ESP_OTA_IMG_PENDING_VERIFY;
}
static void confirm(bool healthy) {
  if(!pending()) return;
  if(healthy && esp_ota_mark_app_valid_cancel_rollback()==ESP_OK) {
    Serial.println("OTA VALID");
    return;
  }
  Serial.println("OTA HEALTH_FAILED"); Serial.flush();
  esp_ota_mark_app_invalid_rollback_and_reboot();
  ESP.restart();
}
static void identity() {
  const auto* part=esp_ota_get_running_partition();
  Serial.printf("OTA %s wifi=off slot=%s pending=%u\n",version,part->label,pending());
}
static void restart(bool) { ESP.restart(); }
static bool boot() { return false; }
static bool tick(bool) { return false; }
}
#else
#include <WiFi.h>
#include <Preferences.h>
#include <esp_http_server.h>
#include <esp_random.h>
#include <atomic>
#include "ota_page.h"

#define COCO_STR1(x) #x
#define COCO_STR(x) COCO_STR1(x)
namespace ota {
constexpr char version[]="COCO-S3-OTA:" COCO_STR(COCO_RELEASE);
constexpr uint32_t magic=0x43a7291b;
RTC_NOINIT_ATTR static uint32_t nextMode;
static bool active=false;
static uint32_t held=0,releasedAt=0;
static bool shortPress=false;
static std::atomic<uint32_t> touched{0},rebootAt{0};
static std::atomic<bool> writing{false};
static char ssid[32],token[33];
static httpd_handle_t server=nullptr;

static bool pending() {
  esp_ota_img_states_t s;
  return esp_ota_get_state_partition(esp_ota_get_running_partition(),&s)==ESP_OK &&
         s==ESP_OTA_IMG_PENDING_VERIFY;
}
static void confirm(bool healthy) {
  if(!pending()) return;
#ifdef COCO_FAIL_HEALTH_TEST
  healthy=false;
#endif
  if(healthy && esp_ota_mark_app_valid_cancel_rollback()==ESP_OK) {
    Serial.println("OTA VALID");
    return;
  }
  Serial.println("OTA HEALTH_FAILED"); Serial.flush();
  esp_ota_mark_app_invalid_rollback_and_reboot();
  ESP.restart();
}
static String passphrase() {
  Preferences prefs;
  if(!prefs.begin("coco-ota",false)) return String();
  String pass=prefs.getString("ap","");
  if(pass.length()!=20) {
    uint8_t bytes[10];esp_fill_random(bytes,sizeof(bytes));
    char buf[21];
    for(unsigned i=0;i<10;++i) snprintf(buf+2*i,3,"%02x",bytes[i]);
    pass=buf;
    if(prefs.putString("ap",pass)!=20) pass="";
  }
  prefs.end();
  return pass;
}
static void identity() {
  const auto* part=esp_ota_get_running_partition();
  Serial.printf("OTA %s ssid=%s slot=%s pending=%u active=%u\n",version,ssid,part->label,pending(),active);
}
static void restart(bool updater) {
  nextMode=updater?magic:0;
  Serial.flush();
  ESP.restart();
}
static bool button() {
  const uint32_t now=millis();
  if(digitalRead(0)==LOW) {
    if(!held) held=now?now:1;
    releasedAt=0;
    return false;
  }
  if(!held) return false;
  if(!releasedAt) { releasedAt=now?now:1; return false; }
  if(now-releasedAt<40) return false;
  const uint32_t duration=releasedAt-held;
  const bool requested=duration>=3000;
  shortPress=duration>=80 && !requested;
  held=0;
  releasedAt=0;
  return requested;
}
static esp_err_t reply(httpd_req_t* r,const char* status,const char* body,const char* type="text/plain; charset=utf-8") {
  httpd_resp_set_status(r,status);
  httpd_resp_set_type(r,type);
  httpd_resp_set_hdr(r,"Cache-Control","no-store");
  httpd_resp_set_hdr(r,"X-Content-Type-Options","nosniff");
  httpd_resp_set_hdr(r,"X-Frame-Options","DENY");
  httpd_resp_set_hdr(r,"Connection","close");
  httpd_resp_send(r,body,HTTPD_RESP_USE_STRLEN);
  // Close connections even for rejected bodies with unread bytes.
  return ESP_FAIL;
}
static esp_err_t page(httpd_req_t* r) {
  return reply(r,"200 OK",kOtaPage,"text/html; charset=utf-8");
}
static esp_err_t status(httpd_req_t* r) {
  const auto* next=esp_ota_get_next_update_partition(nullptr);
  char body[260];
  snprintf(body,sizeof(body),"{\"name\":\"%s\",\"version\":\"%s\",\"slot\":\"%s\",\"release\":%u,\"max\":%u,\"token\":\"%s\",\"unsigned\":%s}",
           COCO_PRODUCT,COCO_VERSION,esp_ota_get_running_partition()->label,COCO_RELEASE,next?next->size:0,token,
#if COCO_OTA_UNSIGNED
           "true"
#else
           "false"
#endif
  );
  return reply(r,"200 OK",body,"application/json");
}
static bool readExact(httpd_req_t* r,uint8_t* dst,size_t n,uint32_t start) {
  while(n) {
    if(millis()-start>120000) return false;
    int got=httpd_req_recv(r,(char*)dst,n);
    if(got<=0) return false;
    dst+=got;
    n-=got;
  }
  return true;
}
struct Transfer {
  bool opened=false;
  esp_ota_handle_t handle=0;
  mbedtls_sha256_context hash;
  Transfer() { writing=true; mbedtls_sha256_init(&hash); }
  ~Transfer() {
    if(opened) esp_ota_abort(handle);
    mbedtls_sha256_free(&hash);
    writing=false;
  }
};
static esp_err_t upload(httpd_req_t* r) {
#if !COCO_OTA_UNSIGNED
  char auth[40]={};
  if(httpd_req_get_hdr_value_str(r,"X-CoCo-Session",auth,sizeof(auth))!=ESP_OK ||
     strcmp(auth,token)!=0) return reply(r,"403 Forbidden","Phiên đã hết hạn. Tải lại trang.");
#endif
  const auto* next=esp_ota_get_next_update_partition(nullptr);
  if(!next || next==esp_ota_get_running_partition() || rebootAt.load() || pending())
    return reply(r,"409 Conflict","Máy chưa sẵn sàng.");
  if(r->content_len<65536 || r->content_len>next->size+128)
    return reply(r,"413 Payload Too Large","Kích thước không hợp lệ.");
  Transfer tx;
  const uint32_t start=millis();
  touched=start;
  uint8_t h[128];
  if(!readExact(r,h,sizeof(h),start))
    return reply(r,"408 Request Timeout","Tải lên bị ngắt.");
#if COCO_OTA_UNSIGNED
  const bool wrapped=(memcmp(h,"COCOS3V1",8)==0);
  if(!wrapped && h[0]!=0xE9)
    return reply(r,"400 Bad Request","Không phải tệp firmware ESP32 (.bin).");
  const size_t totalApp=wrapped?(r->content_len-128):r->content_len;
  if(totalApp<65536 || totalApp>next->size)
    return reply(r,"413 Payload Too Large","Kích thước firmware không hợp lệ.");
  if(esp_ota_begin(next,OTA_WITH_SEQUENTIAL_WRITES,&tx.handle)!=ESP_OK)
    return reply(r,"500 Internal Server Error","Không mở được vùng cập nhật.");
  tx.opened=true;
  if(!wrapped && esp_ota_write(tx.handle,h,sizeof(h))!=ESP_OK)
    return reply(r,"400 Bad Request","Không ghi được firmware.");
  static uint8_t block[4096];
  size_t left=r->content_len-sizeof(h);
  while(left) {
    size_t n=std::min(left,sizeof(block));
    if(!readExact(r,block,n,start)) return reply(r,"408 Request Timeout","Tải lên bị ngắt.");
    if(esp_ota_write(tx.handle,block,n)!=ESP_OK)
      return reply(r,"400 Bad Request","Không ghi được firmware.");
    left-=n;
  }
#else
  if(!trusted(h) || le32(h+12)!=r->content_len-128)
    return reply(r,"400 Bad Request","Sai chữ ký hoặc kích thước gói.");
  if(le32(h+8)<=COCO_RELEASE) return reply(r,"409 Conflict","Cần phiên bản mới hơn.");
  if(mbedtls_sha256_starts(&tx.hash,0)!=0 ||
     esp_ota_begin(next,OTA_WITH_SEQUENTIAL_WRITES,&tx.handle)!=ESP_OK)
    return reply(r,"500 Internal Server Error","Không mở được vùng cập nhật.");
  tx.opened=true;
  static uint8_t block[4096];
  size_t left=le32(h+12);
  while(left) {
    size_t n=std::min(left,sizeof(block));
    if(!readExact(r,block,n,start)) return reply(r,"408 Request Timeout","Tải lên bị ngắt.");
    if(mbedtls_sha256_update(&tx.hash,block,n)!=0 || esp_ota_write(tx.handle,block,n)!=ESP_OK)
      return reply(r,"400 Bad Request","Không ghi được firmware.");
    left-=n;
  }
  uint8_t digest[32];
  if(mbedtls_sha256_finish(&tx.hash,digest)!=0 || memcmp(digest,h+16,32))
    return reply(r,"400 Bad Request","Tệp bị lỗi. Hãy tải lại gói.");
#endif
  tx.opened=false; // esp_ota_end consumes the handle on both success and error.
  if(esp_ota_end(tx.handle)!=ESP_OK || esp_ota_set_boot_partition(next)!=ESP_OK)
    return reply(r,"500 Internal Server Error","Kiểm tra firmware thất bại.");
  esp_err_t result=reply(r,"200 OK","STAGED");
  rebootAt=millis()+2000;
  return result;
}
static bool startServer() {
  WiFi.persistent(false);
  if(!WiFi.mode(WIFI_AP)) return false;
#if COCO_OTA_UNSIGNED
  if(!WiFi.softAP(ssid,nullptr,6,false,2)) return false;
#else
  String pass=passphrase();
  if(pass.length()!=20 || !WiFi.softAP(ssid,pass.c_str(),6,false,2)) return false;
#endif
  uint8_t nonce[16]; esp_fill_random(nonce,sizeof(nonce));
  for(unsigned i=0;i<16;++i) snprintf(token+2*i,3,"%02x",nonce[i]);
  httpd_config_t config=HTTPD_DEFAULT_CONFIG();
  config.stack_size=16384;
  config.recv_wait_timeout=12;
  config.lru_purge_enable=true;
  if(httpd_start(&server,&config)!=ESP_OK) return false;
  httpd_uri_t route={};
  route.method=HTTP_GET;route.uri="/";route.handler=page;
  if(httpd_register_uri_handler(server,&route)!=ESP_OK) return false;
  route.uri="/status";route.handler=status;
  if(httpd_register_uri_handler(server,&route)!=ESP_OK) return false;
  route.method=HTTP_POST;route.uri="/update";route.handler=upload;
  if(httpd_register_uri_handler(server,&route)!=ESP_OK) return false;
  touched=millis();
  return true;
}
static bool boot() {
  pinMode(0,INPUT_PULLUP);
  uint64_t mac=ESP.getEfuseMac();
  snprintf(ssid,sizeof(ssid),"CoCo-%02X%02X",unsigned((mac>>32)&255),unsigned((mac>>40)&255));
  bool requested=nextMode==magic && esp_reset_reason()==ESP_RST_SW && !pending();
  nextMode=0;
  if(!requested) return false;
  if(!startServer()) { Serial.println("ERR ota_ap"); delay(1000); restart(false); }
  active=true; identity();
  Serial.println("OTA READY http://192.168.4.1/");
  return true;
}
#ifdef COCO_USB_TEST
// Bootstrap-only lab transport to the real HTTP server on this same ESP32.
// Serial framing is never enabled in the release application.
static void bridge(unsigned bytes) {
  WiFiClient client;
  if(bytes>4300000 || !client.connect(IPAddress(127,0,0,1),80)) {
    Serial.println("ERR loopback");return;
  }
  Serial.println("SEND");
  uint8_t b[1024];
  while(bytes) {
    size_t n=std::min(size_t(bytes),sizeof(b));
    if(Serial.readBytes(b,n)!=n || client.write(b,n)!=n) {Serial.println("ERR relay");return;}
    bytes-=n; Serial.println("ACK");
  }
  uint32_t t=millis();
  while(millis()-t<15000 && (client.connected()||client.available())) {
    int n=client.read(b,sizeof(b));
    if(n>0){Serial.printf("DATA %d\n",n);Serial.write(b,n);}
    else delay(1);
  }
  Serial.println("DONE");
}
#endif
static bool tick(bool idle) {
  if(!active) {
    if(button() && idle) restart(true);
    return false;
  }
  uint32_t due=rebootAt.load();
  if(due && int32_t(millis()-due)>=0) restart(false);
  if(!writing.load() && !due && (button() || millis()-touched.load()>600000)) restart(false);
  if(Serial.available()){
    String line=Serial.readStringUntil('\n');line.trim();
    if(line=="OTA INFO") identity();
    else if(line=="OTA STOP" && !writing.load() && !rebootAt.load()) restart(false);
    else if(line=="OTA KEY") Serial.println(passphrase());
#ifdef COCO_USB_TEST
    else if(line.startsWith("BRIDGE ")) bridge(line.substring(7).toInt());
#endif
    else Serial.println("ERR ota_mode");
  }
  delay(1);
  return true;
}
}
#endif
