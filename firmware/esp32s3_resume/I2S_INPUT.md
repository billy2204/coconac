# CoCoNac 0.1.1 · Bluetooth LE audio · 2026121706

Wi-Fi is reserved for explicitly requested signed updates. No microphone
samples, credentials or audio services are carried over IP in this profile.
Each window captures 160,000 left-channel samples at 16 kHz while both
radios are off. The ESP32 copies the 24-bit PCM into a separate PSRAM
snapshot, then starts BLE. After the transfer, the BLE stack shuts down.
The next window skips the transfer and an additional 500 ms for settling.
The clips have gaps. Any new DMA overflow or read error rejects the clip.

Start the Mac receiver before powering on or retrying. The default is three
clips. The Mac uses Bleak, NumPy, SciPy, cryptography and the existing
private monitor.json. The firmware build uses the matching monitor_keys.h
generated outside Git. It needs no Mac IP address or Wi-Fi credentials.

```sh
R="$HOME/.local/share/coco/monitor-20261216"
"$R/venv/bin/python" scripts/mic_batch.py --count 3
"$R/venv/bin/python" tests/check_mic_batch.py
"$R/venv/bin/python" tests/check_offline_image.py --batch "$APP"
```

On boot, REC counts the window and BLE TX indicates transfer. The receiver
finds the CoCoNac GATT service acf01800-c074-4dcc-99f9-47ad98ad1852.
Characteristic 1801 in this vendor namespace carries a challenge, proof,
replay offsets and acknowledgement. Characteristic 1802 sends notifications
with a four-byte little-endian offset followed by encrypted data. Standard
Device Information and Battery services are readable during the BLE phase.
The Mac proves possession of the key, verifies AES-GCM, device ID, sample
format and counters, saves the raw WAV, then requests another clip or stops.

SAVED means the requested series ended. RETRY means a snapshot is still in
RAM. After starting the receiver, tap BOOT briefly to retry it or begin
another series. Tap during REC to stop uploads. The local ring keeps running.
Hold BOOT at least 3 seconds and release during capture or idle for manual
OTA. Reboot discards pending data. A lost acknowledgement can cause a repeat.
Compare sequence and first_sample within a boot.

Recordings stay under ~/Documents/CoCo-mic-recordings by default. Compare
the JSON metrics from raw PCM. The listen WAV is independently amplified
and band-limited to 150–3,500 Hz. It cannot be used to compare loudness.
The repeat_102ms value measures normalized correlation at lag 1,639 samples
in that band after discarding the first half-second. This is a diagnostic,
not a measurement of speech intelligibility.

To build with local capture only, disable COCO_BATCH_UPLOAD and use the
offline image check without --batch. For a network/model build disable
COCO_MIC_ONLY too. Use a fresh release counter for any signed update.

# CoCoNac 0.1.1 · Local microphone recorder · 2026121704

Normal boot initializes only local capture, the battery indicator, OLED and USB
commands. GPIO 10 stays low. The Wi-Fi monitor, BLE services, classifiers and
startup tone are inactive. No timer resumes Wi-Fi. The only radio entry point is
the signed updater, requested explicitly by holding BOOT for 3 seconds and
releasing it while powered, or with the USB command `OTA START`.

The OLED shows `MIC REC` and the number of seconds currently retained. The
counter saturates at 30 seconds. The star blinks as samples advance. `MIC STOP`
means the mic is stopped or sample progress has stalled. `MIC DMA ERR` indicates
a read error or overflow. Recording is volatile. The oldest PCM is overwritten
and reset or OTA clears the buffer. The Mac web player is unavailable in this
profile. For wired inspection use `MICSTAT`, `MIC READ 5000` or `MONITOR` with a
sample cursor. To read an entire full buffer, stop with `MIC STOP` first and
resume with `MIC START` afterwards.

To update, enter maintenance as above and use the existing CoCo-78C8 network
and Safari at http://192.168.4.1/. Exit with BOOT again when idle or wait for
the ten-minute timeout. Returning to the network/model profile requires a new
signed build with COCO_MIC_ONLY set to 0 and a higher release counter.

The earlier notes below describe the shared audio format and the full profile.
This recorder uses Arduino-ESP32 3.3.11.

# INMP441 input — board configuration and measured signal test

Arduino-ESP32 **3.3.10**, `ESP_I2S.h` backed by ESP-IDF's new standard driver.
No legacy `driver/i2s.h`. Actual implementation is in `audio_input.h` and sample
conversion/ring contracts are in `audio_pcm.h`.

|Microphone|ESP32-S3|
|---|---|
|VDD|3.3V|
|GND|GND|
|L/R|GND, left|
|SCK/BCLK|GPIO42|
|WS/LRCLK|GPIO40|
|SD/DOUT|GPIO41 input|

`setPins(42,40,-1,41,-1)`; standard Philips/master/RX,16000Hz,32-bit data/slot,
mono left with explicit `I2S_STD_SLOT_LEFT`. No MCLK output. Two32-bit wire slots
require nominal BCLK64×fs=1.024MHz; only left samples enter DMA/user data. This is
configured clocking, not an oscilloscope measurement. The installed library's
Philips slot macro uses the standard one-bit delay. It sets6 DMA descriptors of
240 frames. Callbacks count RX DMA events/bytes/overflows before the RX task starts.

INMP441 supplies24 signed bits in slot bits31..8. `pcm24` sign extends the high24
bits explicitly; `pcm16` takes the signed high16 bits without an arbitrary gain.
The low8 bits after the payload can be high impedance and are never treated as
ADC data. Original S32 slots are retained for audit; WAV24 uses bytes1..3 exactly.
Audio integer containers do not alter the float32 model/tensors.

## Ownership and buffering

A4096-byte-stack task, priority4/core0, blocks only on DMA reads of256 samples.
The model/serial owner stays on the Arduino loop/core1. The task never invokes
the model, writes the feature/session cache, or prints toUSB. The first8000frames
(500ms) after start are discarded as warm-up; this is not a noise calibration.

A30-second ring holds480000×4=1,920,000bytes inPSRAM. A sample cursor identifies
retained ranges; old samples are overwritten as retention expires. This is
separate from DMA overflow, which is a data-loss error. Each shared copy/append
holds the cross-core lock for no more than256samples/1KiB. A snapshot checks
retention on every chunk and rejects overwritten ranges. Snapshots/USB output may
occupy the command owner; the capture task continues. To fetch the entire retained
30seconds without a boundary race, `MIC STOP` first, then `MIC READ 30000`.

Capture starts automatically after model initialization on boot. Failure is
reported as MIC_UNAVAILABLE; model replay remains available for diagnosis.

## Commands

- `MIC START`: idempotent start. Starting after stop clears the raw ring and metrics.
- `MIC STOP`: ask RX task to exit, then disable/free the I2S driver. Keep retainedPCM.
- `MICSTAT`: sample count, retained depth, DMA counters, read errors, warm-up,
  zero/clipped samples, last block RMS/DC/peak and task stack high water.
- `MIC READ milliseconds`:20..30000ms latest raw32 snapshot. Header `AUDIO` provides
  sample rate,24-bit payload/shift8,frame count,first cursor,bytes andCRC32. Exact
  binary bytes,LF and `AUDIO_DONE` follow. Missing/overwritten data rejects.
- `FEAT ...`, then `MIC BENCH 30`: reuse the explicitly supplied immutable test
  feature for30 float32 Invokes, reloading input every time. Before/after mic sample
  counts, DMA/read errors, wall/Invoke time and final reference score are reported.
  It tests concurrent capture; it does not classify the ambient recording.

Native Windows `capture_i2s_windows.py` saves `.s32le`, lossless24-bitWAV and metrics
outsideGit. It never inserts a predicted maturity into ground truth. Current test
has no fruit or maturity label. `i2s_signal_analysis.json` records actual signal
levels, exact raw→WAV match and measured sample rate while the model runs.

Initial3-second capture:48000samples,peak0.07421FS/no clipping. Thirty Invokes took
3.875s total model time while capture advanced64208samples over3.886457s:
16006.35samples/s,zero DMA overflow,zero read errors. The measurement has256-frame
counter granularity; do not call it precision clock calibration. Signal RMS was
−35.04dBFS, with strong low-frequency components; acoustic tap response/SNR is not
measured by a background recording. No fruit-classification accuracy is inferred.

Sources:
- [Espressif Arduino I2S API](https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/i2s.html)
- [TDK INMP441 datasheet](https://invensense.tdk.com/wp-content/uploads/2015/02/INMP441.pdf)

Local source/header hashes and active OPIPSRAM configuration are in
`reports/antigravity_resume/build_flags.json`. The generic copied `build/sdkconfig`
containsQUAD defaults; the actual included `qio_opi/include/sdkconfig.h` selectsOCT.
