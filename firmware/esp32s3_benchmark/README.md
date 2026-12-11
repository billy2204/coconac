# ESP32-S3 ensemble inference benchmark

This sketch runs the committed `artifacts/ensemble/model_int8.tflite` without a microphone. The bundled `model_data.cpp` bytes must match that model. `fixtures.h` contains six frozen, quantized inputs and outputs from the TensorFlow Lite reference backend. Regenerate it on Windows/WSL with `scripts/export_esp32_benchmark_fixtures.py` after changing the model.

The target board tested on 2026-12-11 has ESP32-S3 revision 0.2, 16 MB quad flash, and 8 MB OPI PSRAM. Build with Arduino ESP32 core 3.3.10 and these board options:

```
esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=default
```

The sketch tests six int8 vectors, then times 30 warm inferences at 80, 160, and 240 MHz with a 32 KB tensor arena in internal RAM and PSRAM. It prints `COCO_BENCH_DONE` when complete. Flashing the app binary at `0x10000` assumes the target already has the matching Arduino bootloader and partition table. Back up flash and verify board identity before updating another device.

The ESP32 core's bundled average pooling kernel gave incorrect tensor values for this model on the tested board. The sketch substitutes TFLite Micro's reference average pooling kernel. Its three small per-channel dense heads use explicit int8 dot products and the model's quantization scales. Convolution and max pooling retain the core's optimized kernels.


## Buffered fruit sessions

`fruit_session.h` owns up to seven 800-byte int8 feature windows and their output scores (5,744 bytes total on ESP32-S3). Call `begin(fruit_id)`, then `enqueue(fruit_id, sequence, features, quality_ok)` while collecting. Each accepted window is copied immediately. Duplicate/out-of-order sequence numbers, cross-fruit input, invalid quality flags, and overflow are rejected. The caller must distinguish these return values and report a full buffer rather than silently discard a tap.

Call `finish(fruit_id)` after collection and process `next()` until empty. The interpreter input must be refreshed before every `Invoke()` because its arena can reuse input storage. Dequantize the outputs and call `submit()`. Call `fail()` on an inference error. `result()` returns accepted only for at least five taps, a mean winning score at least 0.65, a margin at least 0.20, and at least 80% agreement. These are provisional engineering defaults, not calibrated probabilities or validated accuracy guarantees. Five-tap agreement requires at least 4/5; seven-tap agreement requires at least 6/7.

An uncertain session may `resume(fruit_id)` to collect additional taps up to seven; it retains previous scores and only processes new windows. A new fruit requires `begin()` to clear previous data. This class has a single task owner; the future I2S acquisition task must hand over immutable windows through a queue. `quality_ok` is supplied by the caller: microphone clipping/noise/onset detection is not implemented by this feature cache.

The sketch currently runs a full 54-vector equivalence test and a five-window replay through the cache. The replay repeats a frozen fixture to test state and numerical stability; it is not a five-tap fruit accuracy test. No microphone or BLE collection path is attached. The data contains only three recordings per test fruit, so the five-to-seven-tap decision policy needs a new independent labeled collection before accuracy can be measured.
