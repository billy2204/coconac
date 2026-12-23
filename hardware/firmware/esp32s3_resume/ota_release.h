#pragma once
// Monotonic release counter independent of user-visible version.
#define COCO_RELEASE 2026122313
#define COCO_PRODUCT "CoCoNac"
#define COCO_VERSION "0.1.4"

// BLE OTA with signed Mac transfers and a local BOOT window for plain SMP. Boot into continuous coconut
// detection (I2S Mic + Dual-Core FP32 AI retrained on 100+100 taps + Buzzer/OLED + BLE results to app).
#define COCO_MIC_ONLY 0
#define COCO_BATCH_UPLOAD 0
#define COCO_WIFI_MONITOR 0
#define COCO_WIFI_OTA 0
#define COCO_BLE_OTA 1
#define COCO_OTA_UNSIGNED 0
#define COCO_AUTO_TAP 1
