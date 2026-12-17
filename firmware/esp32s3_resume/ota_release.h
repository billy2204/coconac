#pragma once
// Monotonic release counter independent of user-visible version.
#define COCO_RELEASE 2026121710
#define COCO_PRODUCT "CoCoNac"
#define COCO_VERSION "0.1.1"

// Focused production mode: No Wi-Fi. Boot directly into continuous coconut
// detection (I2S Mic + Dual-Core FP32 AI + Buzzer/OLED + BLE results to app).
#define COCO_MIC_ONLY 0
#define COCO_BATCH_UPLOAD 0
#define COCO_WIFI_MONITOR 0
#define COCO_WIFI_OTA 0
#define COCO_AUTO_TAP 1
