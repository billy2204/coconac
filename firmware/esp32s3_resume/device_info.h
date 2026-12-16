#pragma once
#include <NimBLEDevice.h>
#include "ota_release.h"
#include "battery_reading.h"

// Nordic UART accepts diagnostic queries only. No audio, settings or updates.
namespace coco_info {
static NimBLECharacteristic *level=nullptr, *status=nullptr, *voltage=nullptr, *network=nullptr;
static bool running=false;
static constexpr char nus[]="6e400001-b5a3-f393-e0a9-e50e24dcca9e";
static NimBLECharacteristic* tx=nullptr;
// Exchange one atomic snapshot between the ADC loop and NimBLE callbacks.
static std::atomic<uint32_t> snapshot{0}, adc{0}, nominal{0};

static void respond(const std::string& query, uint16_t conn) {
  char line[21]; // Fits the default ATT MTU.
  const uint32_t state=snapshot.load(), mv=state&65535;
  if(query=="VER") strcpy(line,COCO_VERSION);
  else if(query=="INFO") strcpy(line,COCO_PRODUCT " " COCO_VERSION);
  else if(query=="RAW") snprintf(line,sizeof line,"%u mV nominal",unsigned(nominal.load()));
  else if(query=="ADC") {
    const uint32_t v=adc.load();
    snprintf(line,sizeof line,"%lu mV span %lu", (unsigned long)(v&65535),(unsigned long)(v>>16));
  } else if(query=="BAT") {
    if(!mv) strcpy(line,"BAT unavailable");
    else snprintf(line,sizeof line,"%u mV %u%%%s",unsigned(mv),unsigned(state>>16),
                  mv>coco_battery::kHigh?" HIGH":"");
  } else strcpy(line,"INFO VER BAT ADC RAW");
  tx->notify((const uint8_t*)line,strlen(line),conn);
}
class Queries final:public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* c,NimBLEConnInfo& peer) override {
    auto v=c->getValue();
    std::string query((const char*)v.data(),v.size());
    while(!query.empty() && (query.back()==13 || query.back()==10))query.pop_back();
    respond(query,peer.getConnHandle());
  }
};
static Queries queries;

static bool text(NimBLEService* svc, const char* id, const char* value) {
  auto* c=svc->createCharacteristic(id,NIMBLE_PROPERTY::READ,48);
  if (!c) return false;
  c->setValue(value);
  return true;
}

static NimBLECharacteristic* detail(NimBLEService* svc,const char* id,const char* label) {
  auto* c=svc->createCharacteristic(id,NIMBLE_PROPERTY::READ,48);
  if (!c) return nullptr;
  auto* desc=c->createDescriptor("2901",NIMBLE_PROPERTY::READ,40);
  if (!desc) return nullptr;
  desc->setValue(label);
  return c;
}

static void refresh() {
  if (!running) return;
  static coco_battery::Reading last{};
  static bool initial=true;
  const coco_battery::Reading now{g_batt_mv,g_batt_pct,g_batt_present};
  char label[48];
  snapshot.store(uint32_t(now.mv)|(uint32_t(now.percent)<<16));
  nominal.store(g_batch.packMv);
  adc.store(uint32_t(g_batch.pinMv)|(uint32_t(g_batch.spreadMv)<<16));
  if (now.present) snprintf(label,sizeof label,"%u mV (2S)%s",unsigned(now.mv),
                           now.mv>coco_battery::kHigh?" HIGH":"");
  else strcpy(label,"No valid battery reading");
  voltage->setValue(label);
  if (WiFi.status()==WL_CONNECTED)
    snprintf(label,sizeof label,"WS %s:8788",WiFi.localIP().toString().c_str());
  else strcpy(label,stream_audio::station ? "Connecting" : "Setup AP 192.168.4.1:8788");
  network->setValue(label);
  const bool changed=last.present!=now.present;
  if (initial || changed) {
    uint8_t flags[3];
    coco_battery::encodeStatus(now,flags);
    status->setValue(flags,sizeof flags);
    if (!initial) status->notify();
  }
  if (initial || last.percent!=now.percent) {
    level->setValue(&now.percent,1);
    if (!initial) level->notify();
  }
  if(!initial && (changed || last.percent!=now.percent ||
     (last.mv>coco_battery::kHigh)!=(now.mv>coco_battery::kHigh)))
    respond("BAT",BLE_HS_CONN_HANDLE_NONE);
  initial=false;
  last=now;
}

static bool start() {
  constexpr char name[]=COCO_PRODUCT;
  if (!NimBLEDevice::init(name)) return false;
  auto* server=NimBLEDevice::createServer();
  if (!server) return false;
  server->advertiseOnDisconnect(true);
  auto* dis=server->createService("180A");
  auto* bas=server->createService("180F");
  auto* extra=server->createService("acf01700-c074-4dcc-99f9-47ad98ad1852");
  if (!dis || !bas || !extra) return false;
  if (!text(dis,"2A29","CoCoNac") || !text(dis,"2A24",COCO_PRODUCT) ||
      !text(dis,"2A27",ESP.getChipModel()) || !text(dis,"2A26",COCO_VERSION) ||
      !text(dis,"2A28","Spatial8k + Legacy FP32")) return false;
  constexpr auto props=NIMBLE_PROPERTY::READ|NIMBLE_PROPERTY::NOTIFY;
  level=bas->createCharacteristic("2A19",props,1);
  status=bas->createCharacteristic("2BED",props,3);
  voltage=detail(extra,"acf01701-c074-4dcc-99f9-47ad98ad1852","Battery pack");
  network=detail(extra,"acf01702-c074-4dcc-99f9-47ad98ad1852","Wi-Fi monitor");
  auto* health=detail(extra,"acf01703-c074-4dcc-99f9-47ad98ad1852","Boot self-test");
  if (!level || !status || !voltage || !network || !health) return false;
  health->setValue(stream_audio::selfTest ? "FP32 pair + I2S OK" : "Self-test failed");
  auto* uart=server->createService(nus);
  if (!uart) return false;
  tx=uart->createCharacteristic("6e400003-b5a3-f393-e0a9-e50e24dcca9e",NIMBLE_PROPERTY::NOTIFY,20);
  auto* rx=uart->createCharacteristic("6e400002-b5a3-f393-e0a9-e50e24dcca9e",
                                     NIMBLE_PROPERTY::WRITE|NIMBLE_PROPERTY::WRITE_NR,20);
  if(!rx || !tx) return false;
  rx->setCallbacks(&queries);
  running=true;
  refresh();
  if (!server->start()) return running=false;
  auto* adv=NimBLEDevice::getAdvertising();
  if (!adv) return running=false;
  adv->setMinInterval(480);
  adv->setMaxInterval(640);
  // Primary packet carries name + DIS/BAS. Put the 128-bit UUID in scan response.
  NimBLEAdvertisementData scan;
  running=adv->setName(name) && adv->addServiceUUID("180A") && adv->addServiceUUID("180F");
  adv->enableScanResponse(true);
  running=running && scan.addServiceUUID(NimBLEUUID(nus)) && adv->setScanResponseData(scan) && adv->start();
  return running;
}
}
