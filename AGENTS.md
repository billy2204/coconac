# CoCo working environment

## Current verified state · 17 Dec 2026

User explicitly requested Mac processing and OTA only. For this task that overrides the older Windows/USB workflow below. Windows was used only to copy the authorized OTA key and saved Wi-Fi configuration. No new model training was performed on Mac.

User requires Bluetooth only for microphone transfer. Never send audio over Wi-Fi. Wi-Fi is reserved for explicitly requested signed firmware OTA. Keep the Mac IP audio bridge off. The superseded Wi-Fi prototype 2026121705 was never sent. Do not deploy it.

The user saw MIC REC. After holding BOOT and releasing, the counter restarted at 00 and advanced. Mac scans did not detect the OTA AP. The scan was stopped and no BLE clip was received. See reports/ble_audio_20261217/STATUS.md.

BLE capture candidate 2026121706 has been built and signed on Mac, with deployment pending visibility of the board's manual CoCo-78C8 OTA AP. Run the private helper CoCoNac-BLE.command in the parent of this worktree for the update from app0 release 2026121704. The helper checks the signature, binary profile and board status before upload. CoCoNac-Receive.command is the BLE receiver only. See firmware/esp32s3_resume/I2S_INPUT.md. Confirm deployment from an authenticated 2026121706 BLE clip. Build success and simulated tests do not prove hardware operation.

The authenticated board c878e48fcba4 running CoCoNac 0.1.1 release 2026121703 in app1 acknowledged signed OTA with `OTA STAGED 2026121704`. After the upload, port 8788 timed out and Mac scans found neither board SSID nor BLE advertising. This does not verify the active partition or microphone after reboot. The Mac monitor on port 8792 was stopped. Earlier LAN and BLE observations apply to older builds.

Release 2026121704 boots directly into local microphone capture with Wi-Fi, BLE and inference off. Check OLED for `MIC REC` and a blinking star. The ring holds only the latest 30 seconds in RAM. Reboot clears it. For manual signed OTA hold BOOT for 3 seconds and release while powered. See firmware/esp32s3_resume/I2S_INPUT.md. For any later network test authenticate the device before trusting a cached address. Runtime keys/audio/cache stay under private ~/.local/share/coco/monitor-20261216.

Actual app slots are 3 MiB each. Preserve the existing partition table. Older four-MiB and USB notes are historical. Build used Arduino-ESP32 3.3.11, 240 MHz, 16 MiB flash, 8 MiB OPI PSRAM. The previous network profile and its 15-second radio pauses are documented in reports/voice_20261217/REPORT.md. Speech was weak despite reduced periodic noise.

Microphone responds acoustically, but low-frequency/DC background is large. New raw-variation gate rejects contaminated windows before normalization; majority-invalid captures clear the fruit cache. Never call this clean audio or improved maturity accuracy. Current report and proposal are reports/device_audio_20261217/REPORT.md and reports/device_audio_20261216/PROPOSAL.md. User still has no fruit; signal and negative-control tests are not labeled fruit validation. Raw PCM and signed binaries remain outside Git.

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
