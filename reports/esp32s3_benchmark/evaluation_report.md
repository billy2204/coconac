# ESP32-S3 inference benchmark, 2026-12-11

## Target and method

- Physical board connected to Mac USB: Espressif ESP32-S3 revision 0.2, MAC `a4:cb:8f:e4:78:c8`, 16 MB quad flash, 8 MB OPI PSRAM, two cores, 240 MHz maximum tested.
- Build on Windows workstation with Arduino ESP32 core 3.3.10; source and fixture generation in Ubuntu WSL `/home/billy/CoCo`.
- Model SHA-256: `08fa71dc92b96e8061c45e373e73285452b03ab0586cf58654440d1ff7e94b62` (39,848 bytes).
- App binary SHA-256: `79be4b444d1a53aec07d65ffc3f5c97c83bb760b4f8383c8c3c6989cdc4bc2e3` (492,880 bytes written at `0x10000`; flash readback hash verified).
- USB serial log: `serial-2026-12-11.txt`. Full 16 MB board backup is kept outside Git at `/Users/billy2204/Documents/CoCo-hardware-backups/esp32s3-a4cb8fe478c8-20261211.bin` on the Mac.
- Six frozen inputs are derived from `artifacts/ensemble/verification_vectors.npz`; expected outputs are from TensorFlow Lite's `BUILTIN_REF` backend. These are numerical checks, not newly recorded fruit samples.

## Measured results

| Arena | CPU | Median Invoke | p95 Invoke | Correct vectors |
| --- | ---: | ---: | ---: | ---: |
| Internal RAM | 80 MHz | 303.717 ms | 303.729 ms | 6/6 |
| Internal RAM | 160 MHz | 151.335 ms | 151.344 ms | 6/6 |
| Internal RAM | 240 MHz | **100.964 ms** | **100.977 ms** | **6/6** |
| PSRAM | 80 MHz | 304.556 ms | 304.574 ms | 6/6 |
| PSRAM | 160 MHz | 152.166 ms | 152.182 ms | 6/6 |
| PSRAM | 240 MHz | 101.801 ms | 101.817 ms | 6/6 |

Each row uses 30 warm inferences of one fixed input. The arena reserves 32,768 bytes; TFLite Micro reports 22,304 bytes used in internal RAM and 22,300 in PSRAM. Internal RAM at 240 MHz is 0.837 ms faster than PSRAM. The measured time includes only `Invoke()`, excluding input copying, audio acquisition, preprocessing, BLE and display.

## Correctness finding

The bundled average pooling kernel changed 118/160 output values at the first ensemble branch for the first vector, with a maximum int8 difference of 70. Convolution and max pooling outputs matched the reference exactly at the checked nodes. Replacing average pooling with the TFLite Micro reference implementation and using explicit per-channel scaling in the three dense heads made all six final outputs match the TFLite reference exactly in both memory placements.

No microphone is connected, so this run does not measure real tap recognition accuracy or full tap-to-result latency. Held-out fruit metrics in the ensemble report remain workstation results.
