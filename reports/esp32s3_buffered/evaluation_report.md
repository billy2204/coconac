# Full model comparison and buffered fruit inference

The complete three-member ensemble is preserved on ESP32-S3; int8 changes numerical precision, not the ensemble membership or architecture.

| Model/backend | Model bytes | Tap accuracy (54 recordings) | Macro-F1 | Fruit accuracy (18 fruits) |
| --- | ---: | ---: | ---: | ---: |
| Full TFLite float32, workstation | 90,428 | 77.78% | 0.6467 | 77.78% |
| TFLite int8, workstation optimized | 39,848 | 77.78% | 0.6467 | 77.78% |
| TFLite int8, workstation reference | 39,848 | 77.78% | 0.6467 | 77.78% |

All 54 predicted classes agree between float32 and int8 reference. Maximum absolute output-score difference is 0.021606 (2.16 percentage points); scores are not calibrated correctness probabilities. Fruit macro-F1 is 0.6822 for all three backends. See `comparison.json` and `predictions.json` for exact metrics and per-fruit predictions.

This is the existing, previously reused test partition, not new independent data. It contains only one premature fruit and three recordings per fruit. No confidence thresholds, model choices, augmentation or calibration were selected from this comparison. The ensemble was refit on all development fruits, including the former validation set; that set cannot now be used for honest calibration of this frozen ensemble. Use grouped out-of-fold development predictions or a new disjoint calibration set in future work, keeping the final confirmation set separate.

## Physical ESP32-S3 results

ESP32-S3 rev 0.2, 16 MB quad flash, 8 MB OPI PSRAM; build on Windows with Arduino ESP32 3.3.10, source and evaluation in Ubuntu WSL. Upload from Mac USB; esptool verified the written app hash. App SHA-256: `d7e409234b493c7a038628b0d31e6d7709de1ea6fb7cc60daefaf9470c9bbf86` (538,224 bytes). Model SHA-256 remains `08fa71dc92b96e8061c45e373e73285452b03ab0586cf58654440d1ff7e94b62`.

- All 54 int8 outputs match TFLite reference byte for byte in internal RAM and PSRAM.
- Single Invoke median at 240 MHz: 100.992 ms internal, 101.861 ms PSRAM, 30 trials per case. Input is refreshed before every inference, and output is checked after every trial. This corrects the earlier benchmark's input reuse risk: the arena may reuse input storage across an invocation.
- Functional five-window cache replay: 505.521 ms internal, 509.779 ms PSRAM. This repeats a fixed high-score fixture five times, so it measures execution and buffer correctness, not independent tap accuracy or benefit from averaging.
- Session memory: 5,744 bytes for seven 800-byte feature windows, output scores and state. Arena reserve 32,768 bytes; internal arena use 22,304 bytes.
- Native C++ state tests with address/undefined-behavior sanitizers pass: cache ownership, invalid output rejection, sequence duplication, cross-fruit rejection, overflow, reset, consensus, insufficient evidence, resuming an uncertain result and inference failure.

## Implemented session behavior

Collect five to seven valid taps under an explicit fruit ID. Cache each input, then run inference once per window after collection. Average all valid output-score vectors instead of discarding low-confidence but usable taps. Require enough valid taps, a winning mean score, margin and agreement; otherwise return uncertain and allow more taps up to seven. A new fruit clears previous data. Failed-quality flags are rejected, but the microphone DSP that computes those flags is not connected yet. The caller must report rejected inputs/overflow, not silently drop them.

Defaults of five taps, winning score 0.65, margin 0.20 and agreement 0.80 are provisional engineering choices. They have not been tuned on the test set and do not imply 65% or 80% real accuracy. The current sketch exercises the class with fixtures; no microphone capture, live onset/quality detection, BLE session controls or complete tap-to-result pipeline is installed.

## Next accuracy work when the microphone is attached

Keep the model and interpreter initialized. Capture lossless 16 kHz mono PCM into a bounded ring, preserve samples before onset, and store each real tap separately in PSRAM. Reproduce the trained 10 ms pre-onset / 190 ms post-onset feature window and preprocessing; waiting longer should not change the model input shape or normalize away clipping evidence. Measure clipping, background level, missing onset and truncated windows before normalization, then pass real quality flags to the session. Keep DMA staging in appropriate internal buffers and use PSRAM for longer storage, following Espressif's external-RAM guidance: https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/external-ram.html .

Collect independent labeled fruits using the actual microphone, mounting and tapping method, with five to seven distinct taps each. Include additional premature fruits, multiple sessions, and noisy settings. Split by fruit before any augmentation/calibration; if multiple sessions contain the same fruit, group them together. Evaluate fruit-level accuracy, macro-F1, per-class recall, rejection/coverage and error rate among accepted fruits. High model confidence can still be wrong; buffer capacity and extra waiting do not correct a systematic microphone mismatch. The existing three-tap mean aggregation already yields 77.78% fruit accuracy, so no improvement in accuracy is claimed from this change.
