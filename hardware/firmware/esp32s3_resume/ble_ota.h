#pragma once
#include "ble_ota_buffer.h"
#include "ble_labels.h"

#if COCO_OTA_UNSIGNED || COCO_WIFI_OTA || COCO_WIFI_MONITOR
#error "CoCoNac BLE update requires a signed BLE-only profile"
#endif

namespace coco_update {
static constexpr char serviceId[]="93fc2100-77c9-4ed8-929b-0043434e4143";
static constexpr char statusId[] ="93fc2101-77c9-4ed8-929b-0043434e4143";
static constexpr char uploadId[] ="93fc2102-77c9-4ed8-929b-0043434e4143";
static Buffer tx;
static SemaphoreHandle_t lock;
static bool disconnected=false, readyForUpdate=false;
static const esp_partition_t *slot=nullptr;
static uint8_t slotIndex=255;
static uint64_t mac=0;
struct Guard {
  Guard() { xSemaphoreTake(lock,portMAX_DELAY); }
  ~Guard() { xSemaphoreGive(lock); }
};

// The callbacks only invalidate old connection state. The main task handles
// parameter negotiation, UART commands, SMP requests and flash operations.
static uint32_t generation=0,connectedAt=0;
static uint16_t peer=0xffff;
static void pollBridge(bool idle);
static void finishSmp(uint8_t error);
class ServerEvents final: public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* s,NimBLEConnInfo& c) override {
    s->setDataLen(c.getConnHandle(),251);
    Guard g;
    ++generation;
    peer=c.getConnHandle();
    connectedAt=millis();
  }
  void onDisconnect(NimBLEServer*,NimBLEConnInfo& c,int) override {
    Guard g;
    if(c.getConnHandle()==peer) { ++generation; peer=0xffff; }
    if(tx.detach(c.getConnHandle())) disconnected=true;
  }
};

class Events final: public NimBLECharacteristicCallbacks {
  void onRead(NimBLECharacteristic* c,NimBLEConnInfo&) override {
    uint8_t status[24]={1};
    const uint32_t release=COCO_RELEASE;
    {
      Guard g;
      status[1]=tx.state; status[2]=tx.error; status[3]=readyForUpdate;
      memcpy(status+4,&release,4);
      memcpy(status+8,&tx.received,4);
      memcpy(status+12,&tx.total,4);
      memcpy(status+16,&mac,6);
      status[22]=slotIndex;
      status[23]=!readyForUpdate;
    }
    c->setValue(status,sizeof status);
  }
  void onWrite(NimBLECharacteristic* c,NimBLEConnInfo& conn) override {
    const auto v=c->getValue();
    if(v.size()<=4) return;
    Guard g;
    if(!readyForUpdate || disconnected || tx.smp) return;
    const uint32_t off=ota::le32(v.data());
    if(tx.state==Receive && tx.owner==0xffff)
      tx.reclaim(conn.getConnHandle(),off,v.data()+4,v.size()-4,millis());
    else tx.put(conn.getConnHandle(),off,v.data()+4,v.size()-4,millis());
  }
};
static ServerEvents serverEvents;
static Events events;

static bool install(NimBLEServer* server) {
  lock=xSemaphoreCreateMutex();
  slot=esp_ota_get_next_update_partition(nullptr);
  const auto* current=esp_ota_get_running_partition();
  if(!lock || !slot || !current || slot==current) return false;
  slotIndex=uint8_t(current->subtype-ESP_PARTITION_SUBTYPE_APP_OTA_0);
  mac=ESP.getEfuseMac();
  auto* service=server->createService(serviceId);
  if(!service) return false;
  auto* status=service->createCharacteristic(statusId,NIMBLE_PROPERTY::READ,24);
  auto* data=service->createCharacteristic(uploadId,NIMBLE_PROPERTY::WRITE|NIMBLE_PROPERTY::WRITE_NR,244);
  if(!coco_gatt::describe(status,"CoCoNac OTA status (binary)") ||
     !coco_gatt::describe(data,"Signed OTA data (binary)")) return false;
  status->setCallbacks(&events);
  data->setCallbacks(&events);
  server->setCallbacks(&serverEvents,false);
  return true;
}
static void enable() {
  const bool ok=!ota::pending();
  Guard g;
  readyForUpdate=ok;
}

static void clearLocked(uint8_t error) {
  if(tx.app) heap_caps_free(tx.app);
  tx.reset(error);
  disconnected=false;
}

// After Complete the GATT callbacks cannot change the payload or free it.
static uint8_t commit() {
  const auto* app=tx.app;
  const uint32_t size=tx.total-128;
  uint8_t digest[32];
  if(!tx.local && (mbedtls_sha256(app,size,digest,0)!=0 || memcmp(digest,tx.header+16,32))) return 6;
  if(mbedtls_sha256(app,size-32,digest,0)!=0 || memcmp(digest,app+size-32,32)) return 6;
  if(app[0]!=0xe9 || app[12]!=9 || app[13]!=0 || app[23]!=1) return 7;
  // A signed package from a different product profile must not strand the board.
  if(tx.local) {
    // The BOOT-authorized route has no signed manifest. Require a newer
    // CoCoNac release marker and the BLE receiver in the application.
    if(!newerImage(app,size,COCO_RELEASE)) return 7;
  }
  char version[48];
  snprintf(version,sizeof version,"COCO-S3-OTA:%u",ota::le32(tx.header+8));
  if((!tx.local && std::search(app,app+size,version,version+strlen(version)+1)==app+size) ||
     std::search(app,app+size,serviceId,serviceId+strlen(serviceId)+1)==app+size) return 7;
  esp_ota_handle_t handle;
  if(esp_ota_begin(slot,OTA_WITH_SEQUENTIAL_WRITES,&handle)!=ESP_OK) return 8;
  for(uint32_t i=0;i<size;i+=4096) {
    if(esp_ota_write(handle,app+i,std::min<uint32_t>(4096,size-i))!=ESP_OK) {
      esp_ota_abort(handle);
      return 9;
    }
    delay(1);
  }
  if(esp_ota_end(handle)!=ESP_OK) return 10;
  if(esp_ota_set_boot_partition(slot)!=ESP_OK) return 11;
  return 0;
}

// Only the Arduino loop verifies signatures, allocates PSRAM and writes flash.
static bool tick(bool idle) {
  if(!lock) return false;
  pollBridge(idle);
  static bool displaying=false;
  static int last=-1;
  Phase phase;
  int percent=0;
  {
    Guard g;
    if(disconnected || tx.expired(millis())) clearLocked(1);
    phase=tx.state;
    if(phase==Receive) percent=int(100ULL*tx.received/tx.total);
  }
  if(phase==Idle || phase==Header) {
    if(displaying) {
      oled_auto_redraw();
      displaying=false;
      last=-1;
    }
    return false;
  }
  if(phase==Check) {
    const auto size=ota::le32(tx.header+12);
    const auto release=ota::le32(tx.header+8);
    uint8_t err=0;
    if(!idle) err=2;
    else if(!ota::trusted(tx.header)) err=3;
    else if(release<=COCO_RELEASE || size<65536 || size>slot->size) err=4;
    auto* app=err?nullptr:(uint8_t*)heap_caps_malloc(size,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    Guard g;
    if(disconnected || err || !app) {
      if(app) heap_caps_free(app);
      clearLocked(disconnected?1:(err?err:5));
    } else tx.accept(app,size,millis());
    return true;
  }
  if(phase==Receive) {
    bool paused;
    { Guard guard; paused=tx.owner==0xffff; }
    if(paused) percent=-2;
    if(last!=percent) {
      char detail[22];
      if(paused) strcpy(detail,"BLE paused");
      else snprintf(detail,sizeof detail,"%d%%",percent);
      oled_show_status("BLE OTA",detail);
      displaying=true;
      last=percent;
    }
    delay(1);
    return true;
  }
  if(phase==Complete) {
    { Guard g; tx.state=Flash; }
    oled_show_status("BLE OTA","Verify / Flash");
    displaying=true;
    const bool wasSmp=tx.smp;
    const uint8_t error=commit();
    {
      Guard g;
      if(error) clearLocked(error);
      else tx.state=Reboot;
    }
    if(wasSmp) finishSmp(error);
    Serial.printf("BLE OTA status=%u\n",error);
    if(!error) {
      oled_show_status("BLE OTA","Restart");
      delay(1500);
      ESP.restart();
    }
  }
  return true;
}
}
