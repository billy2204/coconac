# CoCo working environment

- Run implementation, training, evaluation and quantization on the Windows workstation through SSH (`win`, alias `Windows-Workstation`). Use Ubuntu WSL and repo `/home/billy/CoCo`; its RTX 3070 supports CUDA.
- Mac workspace is used to review and synchronize changes. Do not run training on the Mac.
- Commit source changes and compact deployment artifacts on a dedicated branch so they can be pulled back to the Mac. Keep raw data, environments and training checkpoints out of Git.
- Keep fruit groups disjoint, augment/calibrate only from train, select on validation, and report held-out test results honestly. Never substitute synthetic results for real-data evaluation.

## ESP32-S3 audio hardware (confirmed 14 December2026)

- Board identity: ESP32-S3 QFN56 rev0.2, MAC `a4:cb:8f:e4:78:c8`,16MiB flash,
  8MiB OPI PSRAM,240MHz. HIL ran on Windows COM5. On 15 Dec 2026 the same board was on Mac `/dev/cu.usbmodem101`. Verify current
  port/USBserial/MAC each session rather than assuming the port is unchanged.
- INMP441-compatible I2S mic is now wired: VDD3.3V/GND; L/R=GND(left);
  BCLK GPIO42,WS GPIO40,SD GPIO41. Do not ask again for those pins or mic model.
- Actual framework Arduino-ESP323.3.10: use `ESP_I2S.h`, STD Philips/master/RX,
  mono left32-bit slots at16000Hz. High24bits are signed audio, low8bits are not
  valid payload. Keep model inference float32; audioPCM16/24 is not quantization.
- `firmware/esp32s3_resume/audio_input.h` captures via DMA oncore0; model/session
  owner stays oncore1. Raw30-second PSRAM ring is separate from7-window float cache.
  Capture task must never write the interpreter or fruit-session feature cache.
- User currently has no fruit and requested a signal test. Recordings are unlabeled;
  do not turn model predictions into ground truth or claim fruit accuracy from them.
  Raw samples stay outsideGit, currently `C:\Users\Billy\CoCo-mic-recordings`.
  Evidence/spec: `reports/antigravity_resume/` and `firmware/esp32s3_resume/I2S_INPUT.md`.

## CoCo dual-core deployment (15 Dec 2026)

- Current firmware and evidence are under `artifacts/dual_core` and
  `reports/dual_core`. Original single-model Live firmware is kept for rollback.
- During inference core 1 owns Spatial8k, USB and the session. Core 0 runs I2S RX
  at priority 4 and a separate full-float legacy interpreter at priority 2.
  Keep the feature copy and semaphore boundary. Never share a tensor arena.

## Signed Safari OTA · 2026-12-15

- Current ESP32-S3 app is release 2026121502 in app1, confirmed after a signed
  HTTP update and USB digest check. See reports/ota/REPORT.md and artifacts/ota.
  The earlier dual_core raw image predates OTA. Keep the two 4 MiB app slots.
- Increase COCO_RELEASE for each new build. Use scripts/ota_sign.py on WSL.
  Keep the signing key and the individual Wi-Fi credentials out of source,
  reports and packages. Never ship test bridge or failure injection builds.
- Mac Safari uploaded through a USB HTTP relay. Direct iPhone Wi-Fi testing
  remains open. The web app lives outside Git, with a patch under docs/.

## CoCo hand taps · 2026-12-15

- Current release 2026121503 runs in app0. Previous 2026121502 stays in app1.
  Use reports/robust_s3/REPORT.md and the signed binary in artifacts/ota.
  Increase the release next time. Check USB identity each session.
- Paired inference requires unanimous primary votes before seven taps and
  six of seven at capacity. Both networks must still agree on the mean.
  Live capture expires after 20 s. Waiting for more expires after 60 s.
- Validation used 109 development fruits and cached out-of-fold predictions.
  Report abstention alongside conditional accuracy. No labeled live fruit yet.

## On-device language demo · 2026-12-15

- Release 2026121505 in app0, verified via USB on MAC a4:cb:8f:e4:78:c8.
  App1 has 1504. For a new release increment COCO_RELEASE. Generate both
  untracked weight sources per reports/stories/REPORT.md before compiling.
- The measurement firmware remains the default after power-up. From idle,
  hold BOOT for 1–2.5 seconds or send LM START for the language demo.
  In chat, hold BOOT 3 seconds or send LM STOP to return. No mic in chat.
  Keep Wi-Fi credentials private. No external inference. CoCo-VI is a small
  domain demo. The 8 localhost USB trials do not verify direct Wi-Fi delivery.

## CoCo-Chat · 2026-12-15
- Release 2026121506 verified on the Mac-connected S3 in app1. Previous 2026121505 remains in app0. Current instructions and device measurements are in reports/chat/REPORT.md. Use a higher release number for future updates.
- Chat and fruit measurement use separate boot modes. Hold BOOT for about 1.5 seconds from idle measurement for chat. Hold for 3 seconds in chat to return to measurement. From idle measurement a 3 second hold enters OTA.
- Restore chat_weights.cpp using scripts/restore_chat.py with the deployed package. Keep the older vi_weights.cpp and stories_weights.cpp outside the build directory. The device uses FP32 computation and FP16 chat weight storage. The chat model only sees the previous turn and has a small fixed vocabulary. Never report in-training dialogue examples as held-out accuracy.

## Offline knowledge · 2026-12-15
- Board verified on USB with release 2026121507 in app0, app1 retains 1506. See reports/knowledge/REPORT.md and artifacts/ota/manifest.json.
- The first 54 audio fixtures in pcmdata end at 0xd9af4c. Private knowledge index starts at 0xda0000 and occupies 682224 bytes. Preserve both. Never erase the whole partition to update the app. Keep the index and user snapshot outside Git. A signed app contains only the expected digest, not the index.
- The USB bridge streams R source frames for retrieval in addition to P/T/D. Use the latest scripts/stories_local.py with the matching firmware page. No inference or knowledge search on the Mac. Do not use the older handoff packager for a new release without updating its hard-coded version and target.
