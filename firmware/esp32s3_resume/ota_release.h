#pragma once
// Monotonic signed OTA counter is independent of the user-visible version.
#define COCO_RELEASE 2026121706
#define COCO_PRODUCT "CoCoNac"
#define COCO_VERSION "0.1.1"

// This release boots directly into the local recorder, including after reset.
#define COCO_MIC_ONLY 1
// Bluetooth LE is powered only after a complete 10 s snapshot.
#define COCO_BATCH_UPLOAD 1
