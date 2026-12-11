# ESP32-S3 ensemble inference benchmark

This sketch runs the committed `artifacts/ensemble/model_int8.tflite` without a microphone. The bundled `model_data.cpp` bytes must match that model. `fixtures.h` contains six frozen, quantized inputs and outputs from the TensorFlow Lite reference backend. Regenerate it on Windows/WSL with `scripts/export_esp32_benchmark_fixtures.py` after changing the model.

The target board tested on 2026-12-11 has ESP32-S3 revision 0.2, 16 MB quad flash, and 8 MB OPI PSRAM. Build with Arduino ESP32 core 3.3.10 and these board options:

```
esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=default
```

The sketch tests six int8 vectors, then times 30 warm inferences at 80, 160, and 240 MHz with a 32 KB tensor arena in internal RAM and PSRAM. It prints `COCO_BENCH_DONE` when complete. Flashing the app binary at `0x10000` assumes the target already has the matching Arduino bootloader and partition table. Back up flash and verify board identity before updating another device.

The ESP32 core's bundled average pooling kernel gave incorrect tensor values for this model on the tested board. The sketch substitutes TFLite Micro's reference average pooling kernel. Its three small per-channel dense heads use explicit int8 dot products and the model's quantization scales. Convolution and max pooling retain the core's optimized kernels.
