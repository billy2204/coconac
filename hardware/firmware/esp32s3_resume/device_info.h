#pragma once
#include "ble_labels.h"
#include <esp_mac.h>
#include <atomic>
#include "ble_display.h"
#include "ota_release.h"
#include "battery_reading.h"
#include "recovery.h"
#if COCO_BLE_OTA
#include "ble_ota.h"
#endif

// Pure Bluetooth LE service matching coconac-web (bleService.ts):
// sends coconut tap inference results and battery telemetry to the app.
namespace coco_info {
static constexpr char kCocoServiceUuid[] = "4fafc201-1fb5-459e-8fcc-c5c9c331914b";
static constexpr char kCharInferUuid[]   = "beb5483e-36e1-4688-b7f5-ea07361b26a8";
static constexpr char kCharTelemUuid[]   = "beb5483e-36e1-4688-b7f5-ea07361b26a9";
static constexpr char kCharCtrlUuid[]    = "beb5483e-36e1-4688-b7f5-ea07361b26aa";

static NimBLECharacteristic *infChar = nullptr;
static NimBLECharacteristic *telChar = nullptr;
static NimBLECharacteristic *battLevelChar = nullptr;
static bool running = false;
static uint16_t seqCounter = 0;

static std::atomic<int> pendingLanguage{-1};
}
#if COCO_BLE_OTA
#include "ble_bridge.h"
#endif
namespace coco_info {
class ControlCallbacks final : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* c, NimBLEConnInfo&) override {
    auto v = c->getValue();
    std::string cmd((const char*)v.data(), v.size());
    while (!cmd.empty() && (cmd.back() == 13 || cmd.back() == 10)) cmd.pop_back();
    if (cmd == "LANG:VI") pendingLanguage=COCO_LANG_VI;
    else if (cmd == "LANG:EN") pendingLanguage=COCO_LANG_EN;
    else if (cmd == "LANG:BI") pendingLanguage=COCO_LANG_BI;
  }
};
static ControlCallbacks ctrlCallbacks;

static void writeLe16(uint8_t* dst, uint16_t v) {
  dst[0] = uint8_t(v & 0xFF);
  dst[1] = uint8_t((v >> 8) & 0xFF);
}

static uint16_t probToU16(float p) {
  if (!(p > 0.0f)) return 0;
  if (p >= 1.0f) return 10000;
  return uint16_t(lrintf(p * 10000.0f));
}

// Send 19-byte little-endian inference packet decoded by coconac-web/bleService.ts.
static void sendInference(uint8_t predClass, const float probs[3], uint8_t qualityFlag,
                          uint16_t dspMs, uint16_t inferMs, uint16_t totalMs) {
  if (!running || !infChar) return;
  uint8_t pkt[19] = {};
  pkt[0] = 1; // proto_ver
  writeLe16(pkt + 1, ++seqCounter);
  pkt[3] = 3; // num_classes
  pkt[4] = predClass;
  writeLe16(pkt + 5, probToU16(probs[0]));
  writeLe16(pkt + 7, probToU16(probs[1]));
  writeLe16(pkt + 9, probToU16(probs[2]));
  pkt[11] = 0; // mic_id: 0 = INMP441
  pkt[12] = qualityFlag; // 0 = OK, 1 = NO_ONSET, 2 = LOW_SIGNAL, 3 = CLIPPING
  writeLe16(pkt + 13, dspMs);
  writeLe16(pkt + 15, inferMs);
  writeLe16(pkt + 17, totalMs);
  infChar->setValue(pkt, sizeof(pkt));
  infChar->notify();
}

// Human-readable values alongside the binary web protocol.
static NimBLECharacteristic *progress=nullptr, *result=nullptr, *battery=nullptr;
static NimBLECharacteristic *overview=nullptr;
static char serial[18];
static constexpr char hardware[]="ESP32-S3 N16R8";

static NimBLECharacteristic* displayField(NimBLEService* service, const char* id,
                                          const char* title, const char* initial) {
  auto* field=service->createCharacteristic(id,NIMBLE_PROPERTY::READ|NIMBLE_PROPERTY::NOTIFY,20);
  if (!coco_gatt::describe(field,title,true)) return nullptr;
  field->setValue(initial);
  return field;
}

static bool installDisplay(NimBLEServer* server) {
  auto* svc=server->createService("93fc2200-77c9-4ed8-929b-0043434e4143");
  if (!svc) return false;
  // Keep the field labels in the value for scanners that only show UUIDs.
  overview=svc->createCharacteristic("93fc2205-77c9-4ed8-929b-0043434e4143",NIMBLE_PROPERTY::READ,144);
  if (!coco_gatt::describe(overview,"CoCoNac device summary",true)) return false;
  progress=displayField(svc,"93fc2201-77c9-4ed8-929b-0043434e4143","Tap progress","#1 READY");
  result=displayField(svc,"93fc2202-77c9-4ed8-929b-0043434e4143","Last confirmed fruit","CHUA CO KET QUA");
  battery=displayField(svc,"93fc2204-77c9-4ed8-929b-0043434e4143","Battery voltage and level","PIN N/A");
  auto* version=svc->createCharacteristic("93fc2203-77c9-4ed8-929b-0043434e4143",NIMBLE_PROPERTY::READ,24);
  if (!progress || !result || !battery || !coco_gatt::describe(version,"Firmware version",true)) return false;
  version->setValue(COCO_VERSION);
  return true;
}

static void publish(NimBLECharacteristic* field,const char* text) {
  field->setValue(text);
  field->notify();
}

static void idle(unsigned id) {
  if (running) publish(progress,coco_display::ready(id).text);
}

static void progressStep(unsigned id,unsigned count,unsigned target) {
  if (!running) return;
  char text[21]={};
  snprintf(text,sizeof text,"#%u %u/%u",id,count,target);
  publish(progress,text);
}

static void report(const coco_auto::Session& fruit,const coco_auto::Decision& d,
                   uint16_t dspMs,uint16_t inferMs) {
  if (!running) return;
  const auto message=coco_display::format(fruit,d);
  if (message.finalResult) {
    // Both result formats describe the OLED decision, never the last tap alone.
    publish(result,message.text);
    sendInference(d.label,d.mean,0,dspMs,inferMs,dspMs+inferMs);
  }
  publish(progress,message.text);
}

static void refresh() {
  if (!running) return;
  uint8_t tel[8] = {};
  writeLe16(tel + 0, g_batt_present ? g_batt_mv : 0);
  tel[2] = g_batt_present ? g_batt_pct : 0;
  uint16_t arena16 = interpreter ? uint16_t(interpreter->arena_used_bytes() / 16) : 0;
  writeLe16(tel + 3, arena16);
  tel[5] = 0; // activeMic = inmp441
  tel[6] = 3; // numClasses = 3
  tel[7] = g_self_test_ok ? 1 : 0;
  telChar->setValue(tel, sizeof tel);
  // Refresh the cached value even without subscribers. Do not retain stale charge.
  battLevelChar->setValue(&g_batt_pct, g_batt_present ? 1 : 0);
  char voltage[21]="PIN N/A";
  if (g_batt_present && g_batt_mv>coco_battery::kHigh)
    snprintf(voltage,sizeof voltage,"%u mV CHECK ADC",unsigned(g_batt_mv));
  else if (g_batt_present)
    snprintf(voltage,sizeof voltage,"%u mV %u%%",unsigned(g_batt_mv),unsigned(g_batt_pct));
  battery->setValue(voltage);
  // Printable ASCII is also valid UTF-8. A single read works without a UUID database.
  char summary[144];
  snprintf(summary,sizeof summary,"Name: %s | Firmware: %s | Model MAC: %s | Hardware: %s | Battery: %s",
           COCO_PRODUCT,COCO_VERSION,serial,hardware,voltage);
  overview->setValue(summary);
  if (NimBLEDevice::getServer()->getConnectedCount()) {
    telChar->notify();
    battery->notify();
    if (g_batt_present) battLevelChar->notify();
  }
}

static bool start() {
  if (!NimBLEDevice::init(COCO_PRODUCT)) return false;
  NimBLEDevice::setMTU(247);
  auto* server = NimBLEDevice::createServer();
  if (!server) return false;
  server->advertiseOnDisconnect(true);

  // Present standard services before proprietary services in GATT discovery.
  auto* dis=server->createService(NimBLEUUID(uint16_t(0x180A)));
  auto* bas=server->createService(NimBLEUUID(uint16_t(0x180F)));
  if (!dis || !bas) return false;
  uint8_t mac[6];
  if (esp_read_mac(mac,ESP_MAC_EFUSE_FACTORY)!=ESP_OK) return false;
  snprintf(serial,sizeof serial,"%02X:%02X:%02X:%02X:%02X:%02X",
           mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);
  auto info=[dis](uint16_t uuid,const char* label,const char* value) {
    auto* c=dis->createCharacteristic(NimBLEUUID(uuid),NIMBLE_PROPERTY::READ,32);
    if (!coco_gatt::describe(c,label,true)) return false;
    c->setValue(value);
    return true;
  };
  if (!info(0x2A29,"Manufacturer Name",COCO_PRODUCT) ||
      !info(0x2A24,"Model Number (factory MAC)",serial) ||
      !info(0x2A25,"Serial Number",serial) ||
      !info(0x2A26,"Firmware Revision",COCO_VERSION) ||
      !info(0x2A27,"Hardware Revision",hardware) ||
      !info(0x2A28,"Software Revision",COCO_VERSION)) return false;
  battLevelChar=bas->createCharacteristic(NimBLEUUID(uint16_t(0x2A19)),NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY,1);
  if (!coco_gatt::describe(battLevelChar,"Battery Level (%)")) return false;

#if COCO_BLE_OTA
  if(!coco_update::installBridge(server)) return false;
#endif
  if (!installDisplay(server)) return false;
  auto* cocoSvc = server->createService(kCocoServiceUuid);
  if (!cocoSvc) return false;
  infChar = cocoSvc->createCharacteristic(kCharInferUuid, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY, 20);
  telChar = cocoSvc->createCharacteristic(kCharTelemUuid, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY, 8);
  auto* ctrlChar = cocoSvc->createCharacteristic(kCharCtrlUuid, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR, 32);
  if (!coco_gatt::describe(infChar,"Fruit classification (binary)") ||
      !coco_gatt::describe(telChar,"Device telemetry (binary)") ||
      !coco_gatt::describe(ctrlChar,"OLED language",true)) return false;
  ctrlChar->setCallbacks(&ctrlCallbacks);
#if COCO_BLE_OTA
  if (!coco_update::install(server)) return false;
#endif
  running = true;
  refresh();
  if (!server->start()) return running = false;

  // Mark the new attribute layout for subscribed bonded clients after OTA.
  if (ota::pending()) server->sendServiceChangedIndication();
  auto* adv = NimBLEDevice::getAdvertising();
  if (!adv) return running = false;
  NimBLEAdvertisementData primary,scan;
  primary.setFlags(BLE_HS_ADV_F_DISC_GEN|BLE_HS_ADV_F_BREDR_UNSUP);
  primary.setName(COCO_PRODUCT);
  primary.addServiceUUID(kCocoServiceUuid);
#if COCO_BLE_OTA
  scan.addServiceUUID(coco_update::nusId);
#endif
  if (!scan.setCompleteServices16({NimBLEUUID(uint16_t(0x180A)),NimBLEUUID(uint16_t(0x180F))})) return running=false;
  scan.addTxPower();
  adv->enableScanResponse(true);
  if(!adv->setAdvertisementData(primary) || !adv->setScanResponseData(scan)) return running=false;
  adv->setMinInterval(32);
  adv->setMaxInterval(64);
  running = adv->start();
  return running;
}
}
