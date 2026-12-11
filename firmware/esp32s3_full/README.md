# ESP32-S3 full configuration and PCM front-end experiment

This is an experimental verification firmware, not a microphone product release. It keeps the complete float32 ensemble, with no training, model selection or confidence tuning. Original `artifacts/ensemble/` and `reports/esp32s3_float/` remain untouched.

## Configuration and build

Use Arduino ESP32 3.3.10 on Windows. The sketch FQBN is fixed in `build-windows.ps1`: ESP32-S3 / CPU240 / USB hardware CDC / FlashSize16M / QIO / OPI PSRAM / custom partitions. The Arduino QIO menu deliberately uses DIO bootstrap image mode and QIO boot configuration; see the installed core proof in `reports/esp32s3_fullconfig/arduino-qio-bootstrap.txt`. Do not infer runtime configuration solely from the ROM `mode:DIO` line.

`partitions.csv` maps the complete 16 MiB address space available to partitions: NVS and OTA metadata, two 4 MiB OTA slots, a 0x7e0000-byte PCM data partition, and a 64 KiB coredump partition. Existing NVS offset is preserved. All partitions after reserved boot/table space are contiguous and the last ends at 0x1000000. Backup and identity checks are mandatory before replacing a table on another board.

The SDK provides precompiled TFLite Micro. The sketch adds `-ffp-contract=off`; this does not rebuild the library. SDK flags/config and archive hash are recorded. Exact per-translation-unit flags of the stripped prebuilt TFLM archive were not available, so they are not claimed.

## PCM fixture blob

`scripts/export_fullconfig_fixtures.py` generates `assets.h/.cpp`, DSP tables, `fixture_manifest.json` and `fixtures.bin`. The blob contains 54 true-length PCM clips, PC-cut 200 ms windows, and reference features/scores for the existing and portable front-ends. PCM transport is int16; filters, FFT, log-mel, cache and model math are float32. Shape tensors may be int32.

The blob is 5,812,044 bytes and stays outside Git at `C:/Users/Billy/CoCo-fullconfig-artifacts/fixtures.bin`. Generate it from canonical data; do not fill missing recordings by replaying another fruit. There are 15 short imported WAVs in the full dataset, of which three occur in this test subset; record lengths are preserved rather than treated as three-second clips. Both model and fixture SHA-256 are checked at boot.

## Serial interface

Boot runs the original-feature 54-vector model comparison and prints READY only on success. Commands:

- `M`: full model location {flash, PSRAM, internal} × arena {internal, PSRAM}; 30 refreshed-input timed invokes per cell.
- `C`: layer 1 PCM-cut → chip log-mel → model; layer 2 true-length raw PCM → portable v1 → log-mel → model. Report PC parity and baseline drift separately.
- `S`: real three-recording-per-fruit functional sessions (`min_taps=3`, test only); then 5/7 unique-record timing workloads across mixed fruits with no emitted session label. Aggregation checksum makes the mean-score arithmetic observable to the compiler.
- `F`: negative hash, invalid zlib, injected allocator failure, feature-queue overflow and nonfinite output/state failure tests. Allocator failure is injected, not actual hardware OOM.
- `R`: begin a partial volatile session; reset and send `T` to verify no old session/result survives.
- `T`: report volatile session state.

The boot prints memory capacities, active app partition and headroom, actual app size, CPU/flash clock and stack high-water information. `StackType_t` is one byte on this target; the log records units and type size explicitly.

## Portable v1 contract

`src/coco/portable_frontend.py` is the reusable Python reference. `frontend.h` implements the same causal, zero-state per-clip SOS filter, energy onset, 10 ms pre/190 ms post cut and peak normalization. Log-mel uses exported periodic Hann400, FFT512, hop160, Slaney mel40 over80..8000Hz, zero padding with center=True, first20 frames, natural log(power+1e-6). It is explicitly different from the baseline zero-phase/hybrid onset front-end. No claim is made that the original front-end is impossible to port.

The source interface includes a functioning partition fixture source and an unconfigured I2S placeholder. No I2S pins/driver/task are initialized because the user supplied no pins. No simultaneous I2S capture/inference or real microphone accuracy has been tested.

## Reproduction sequence

On Windows/WSL `/home/billy/CoCo`:

1. Place the original source spreadsheet at `C:/Users/Billy/CoCo-source-audit.xlsx` (Mac copy is `data/external/caladcad/coconut_acoustic_signals.xlsx`).
2. Run `.venv/bin/python scripts/audit_fullconfig_measure.py` and `.venv/bin/python scripts/audit_fullconfig_xlsx.py`; they create `/tmp/coco-full-audit/` measurements/fixtures. No baseline model is modified.
3. Run `.venv/bin/python scripts/export_fullconfig_fixtures.py` to regenerate the blob and small tables.
4. Native DSP check: `g++ -std=c++17 -O2 -ffp-contract=off -Ifirmware/esp32s3_full tests/firmware/fullconfig_dsp_test.cpp firmware/esp32s3_full/assets.cpp -o /tmp/coco-full-audit/native_dsp`, then run it with the blob path.
5. Copy this sketch to the Windows scratch folder expected by `build-windows.ps1` and run that script. The Arduino CLI may print the overall 16 MB limit for custom scheme; the actual OTA slot limit is 4 MiB and must be checked independently.
6. On the Mac connected to the known board, verify MAC, backup and generated partition ranges before flashing bootloader/table/app/fixture at the offsets in `flash-manifest.json`. The raw flash backup remains outside Git.
7. Capture three reset runs plus `M/C/S/F/R/reset/T`. Logs live in `reports/esp32s3_fullconfig/`. Run `scripts/summarize_fullconfig.py` on WSL to verify/parse the final logs.

The original experiment used a serial capture helper on Mac only; all implementation, native tests, model/DSP evaluation and building ran on Windows/WSL.
