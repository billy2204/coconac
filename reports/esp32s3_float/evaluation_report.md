# Full model and lossless float32 deployment, 2026-12-11

The selected deployment is **full float32 with lossless zlib storage**, not int8. All three ensemble members and all 19,617 Keras parameters are preserved. The current full model already fits the tested ESP32-S3, so no architecture pruning or reduction in numerical precision is needed.

## Model comparison

| Representation | Bytes | Meaning |
| --- | ---: | --- |
| Original Keras archive | 453,634 | Saved model archive, including model serialization/metadata |
| Original full float32 TFLite | 90,428 | Inference graph and full-precision weights |
| Selected lossless float32 payload | 74,932 | Same float32 TFLite, zlib storage; 17.1363% smaller |

Converting the Keras archive to an inference flatbuffer is different from pruning the architecture. Lossless packing preserves the 90,428-byte flatbuffer exactly. Compression does not reduce inference arena size or the expanded model footprint in PSRAM.

Raw SHA-256: `44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432`.
Packed SHA-256: `73f1e23cbd68df30274558414fc0550ab4682023b181099971474628df40f82b`.
Selected app SHA-256: `463d32350aeca4d1660808dfc1e0160ff3c8a7af3079ada23ba7578369fe15b6` (702,912 bytes).
Raw baseline app SHA-256: `1daed79cce2465b9169b1d8156cf192963565dbfc57162f386b0314959e93bad` (716,304 bytes).
The application contains verification fixtures and firmware as well as the model; model size and complete app size must not be confused.

## Accuracy and numerical equivalence

Evaluation was run on Windows/Ubuntu WSL. The full Keras model and original float32 TFLite have zero class disagreements on the existing 54-recording / 18-fruit test. Tap accuracy is 77.78%, tap macro-F1 0.6467, fruit accuracy 77.78%, fruit macro-F1 0.6822. Maximum Keras-to-TFLite score difference is 0.0000003576.

Both the raw and lossless full-float32 deployments were tested on the physical ESP32-S3. Each matched all 54 expected classes. Maximum absolute score difference from workstation float32 reference is 0.000000238. Lossless startup verifies the exact full-model SHA-256 before inference, proving that no model bytes change during compression/decompression. The exporter also checks that model tensors do not use int8, uint8 or int16 quantized types; shape tensors may still use int32.

The 54 recordings are from the same previously reused test partition, with one premature fruit. This is not new independent evidence of real-world accuracy. No thresholds or compression choices were tuned against test labels; lossless compression was chosen to preserve every original model byte.

## Hardware measurements

Target: ESP32-S3 rev 0.2, MAC a4:cb:8f:e4:78:c8, 16 MB quad flash, 8 MB OPI PSRAM, 240 MHz. Build: Windows Arduino ESP32 core 3.3.10. Flashing used Mac USB; esptool verified the app write.

| Measurement | Raw full float32 | Lossless full float32 |
| --- | ---: | ---: |
| Startup decompression | None | 18.187 ms, once |
| Median Invoke, 10 trials | 187.308 ms | 186.300 ms |
| Maximum Invoke, 10 trials | 187.573 ms | 186.608 ms |
| Actual tensor arena use | 42,028 bytes | 42,028 bytes |
| Arena reservation | 131,072 bytes | 65,536 bytes |
| Expanded model in PSRAM | None (read from flash) | 90,428 bytes |
| Five-window cache replay | Not in baseline build | 932.123 ms |

Timing differences reflect memory placement and are not accuracy improvements. Input is reloaded before every timed inference and the output is verified. The selected implementation uses 22,544 bytes for seven cached float32 feature windows and session state. The decompressor uses 10,992 bytes of temporary internal heap and releases it before allocating the arena. At arena initialization the selected build reports 280,120 bytes internal heap and 8,293,932 bytes PSRAM free.

The five-window replay uses one frozen input repeatedly to test caching and float32 execution. It excludes microphone acquisition, onset detection, feature extraction, BLE and display. No real multi-tap fruit recognition improvement is claimed.

One initial USB log capture was interrupted with a macOS `Device not configured` error after allocation; that incomplete log is preserved. The USB device reappeared and the next full reset run completed with all checks passing. Two additional reset runs also completed successfully, including all 54 vectors, ten timing trials, model hash verification, and the five-window float cache. Logs are stored alongside this report.

## Rationale and remaining measurement

This board has enough flash and RAM for the original float32 graph. Lossless packing meets the request to avoid int8 while preserving the full model's numerical precision. There is no reason to fill unused memory solely to make the model close to the hardware limit. Any future larger architecture must be justified by grouped development validation and an independent fruit confirmation set.

The original preference remains: collect five to seven distinct valid taps and allow delayed completion; return uncertain when scores disagree. Float32 cache behavior is covered by native tests, while physical sessions still require a microphone and real quality flags.
