# Full float32 inference with lossless model packing

This target uses the complete three-member ensemble as float32, without int8/int16 quantized inference. `model_blob.cpp` stores either the original float32 TFLite bytes (`COCO_MODEL_RAW=1`) or a zlib-compressed copy (default). The packed model is decompressed into PSRAM once at startup; its SHA-256 must match the full original before the interpreter is constructed. Inference then uses float32 reference kernels. No pruning, retraining, calibration or precision reduction is performed.

Run `scripts/export_lossless_float.py` from Windows/Ubuntu WSL to regenerate artifacts, the two conditional C arrays, fixtures, model hash and a copy of the shared fruit-session header. The primary session implementation remains in `firmware/esp32s3_benchmark/fruit_session.h`; rerun this exporter after changing it. Native tests cover int8 legacy cache and float32 cache ownership independently.

Build with Arduino ESP32 core 3.3.10 and FQBN:

```
esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=default
```

Default build property `compiler.cpp.extra_flags=-DCOCO_MODEL_RAW=0` selects the lossless model. Set the flag to `1` for the raw baseline. The included PowerShell script uses the Windows tool and scratch paths configured for the workstation. The raw baseline artifact was built before adding the float cache replay and before reducing the arena reserve from 128 to 64 KiB; its graph and 54-vector numerical comparison are identical to the selected build.

The selected firmware reserves a 64 KiB arena in internal RAM. Decompression uses the ESP32-S3 ROM tinfl implementation; its 10,992-byte state is heap allocated and released before inference, avoiding a large temporary on the Arduino task stack. The full model requires 90,428 bytes in PSRAM after decompression. Only the compressed payload is compiled into the selected build; the raw array is excluded by the preprocessor.

Five-to-seven tap sessions use `FloatFruitSession`: float32 features remain float32 in the cache, consuming 22,544 bytes on the tested board. The default sketch runs the 54 frozen numerical fixtures and a five-window replay, then idles. It is a hardware verification program; there is no microphone/quality-detection/BLE acquisition path attached yet. The five-window replay repeats one fixture and does not measure multi-tap accuracy.

The application binaries assume the existing Arduino bootloader and partition layout with app at `0x10000`. The original full 16 MB flash backup and prior int8 artifacts remain available for recovery. Verify chip identity and flash layout before flashing another board.
