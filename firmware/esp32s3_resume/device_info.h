#pragma once
#include <NimBLEDevice.h>
#include <atomic>
#include "ota_release.h"
#include "battery_reading.h"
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
  if (telChar) telChar->setValue(tel, sizeof(tel));
  if (battLevelChar && g_batt_present) {
    battLevelChar->setValue(&g_batt_pct, 1);
  }
}

static bool start() {
  if (!NimBLEDevice::init(COCO_PRODUCT)) return false;
  NimBLEDevice::setMTU(247);
  auto* server = NimBLEDevice::createServer();
  if (!server) return false;
  server->advertiseOnDisconnect(true);

  auto* cocoSvc = server->createService(kCocoServiceUuid);
  auto* dis = server->createService("180A");
  auto* bas = server->createService("180F");
  if (!cocoSvc || !dis || !bas) return false;

  infChar = cocoSvc->createCharacteristic(kCharInferUuid, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY, 20);
  telChar = cocoSvc->createCharacteristic(kCharTelemUuid, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY, 8);
  auto* ctrlChar = cocoSvc->createCharacteristic(kCharCtrlUuid, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR, 32);
  battLevelChar = bas->createCharacteristic("2A19", NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY, 1);
  auto* mfg = dis->createCharacteristic("2A29", NIMBLE_PROPERTY::READ, 24);
  auto* mdl = dis->createCharacteristic("2A24", NIMBLE_PROPERTY::READ, 24);
  auto* fw  = dis->createCharacteristic("2A26", NIMBLE_PROPERTY::READ, 24);
  if (!infChar || !telChar || !ctrlChar || !battLevelChar || !mfg || !mdl || !fw) return false;

  mfg->setValue("CoCoNac");
  mdl->setValue(COCO_PRODUCT);
  fw->setValue(COCO_VERSION);
  ctrlChar->setCallbacks(&ctrlCallbacks);

#if COCO_BLE_OTA
  if(!coco_update::install(server)) return false;
#endif
  running = true;
  refresh();
  if (!server->start()) return running = false;

  auto* adv = NimBLEDevice::getAdvertising();
  if (!adv) return running = false;
  adv->setMinInterval(320);
  adv->setMaxInterval(480);
  adv->setName(COCO_PRODUCT);
  adv->addServiceUUID(kCocoServiceUuid);
  adv->enableScanResponse(true);
  running = adv->start();
  return running;
}
}
