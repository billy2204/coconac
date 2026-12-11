# Robustness research protocol — 12/12/2026

Authorization: user explicitly asks research, training and additional data. Target remains offline ESP32-S3, float32. Windows/WSL CUDA only. Baselines kept immutable. No physical microphone is attached.

## Fixed evaluation design

- Development109 fruit IDs (108 duplicate-connected groups), historical test18 fruit IDs unchanged. CAL040/041 grouped together by identical WAV SHA. Audit source hashes and fail if development/test share WAV data. Original44.1kHz workbook contains the same fruit cohort; it is recovered bandwidth, NOT additional independent fruit data.
- Reuse exactly the 3 outer fruit/hash-disjoint folds from reports/portable_training/folds.json. Within each outer train, choose stratified group-disjoint 20% inner validation seed73. Choose epochs using inner validation ONLY, then refit on all outer train at fixed epoch count. Outer folds score configuration selection; they are not unbiased outer nested estimates after selecting from them. No early stopping on outer fold.
- Clean fruit mean probabilities primary reporting, balanced accuracy, macroF1, class recall and confusion. Additional majority vote and ridge-balanced aggregation reported; choose aggregation via development only.
- Primary robustness rank: 0.7 clean fruit macroF1 + 0.3 fruit macroF1 under fixed 15dB real ESC50 background corruption. Stress metrics describe synthetic mixtures, not real target-microphone performance. Do not choose parameters from historical test.
- After configuration/epoch/aggregation/calibration locked, evaluate historical54 recordings/18 fruits once for this research round. Do not search more configurations from those results. If not improved retain baseline.

## Finite candidates

1. Frozen CLAP larger_clap_general audio embeddings, pinned HF revision ada0c23a36c4e8582805bb38fec3905903f18b41; zero-padding, no repeated-waveform artificial events. Regularized linear/RBF heads and MLP (128/64, dropout0.3, class/fruit balancing), fit from train-fold only. Benchmark/teacher Windows, never pretend CLAP fits ESP32.
2. Student frequency CNN on portable-v1 16kHz/40x20 input, all detected-event windows. Compare clean training with robust waveform augmentation (real environmental noise, time/gain/microphone EQ), and fixed regularization. Standard convolutions only; no integer quantization.
3. Bandwidth-preserving student: causal32kHz and mel64 spanning80..15000Hz; FFT1024, Hann800/hop320, 200ms windows. Evaluate the same detected event offsets and same fruit folds. Can use ESP32 but requires a NEW declared DSP contract; no silent change to old firmware.
4. Resonance-spectrum compact head (pooled log spectrum/mel, decay features), regularized linear/MLP/RBF model to test whether CNN is needed. Scalers/PCA fit only on train.
5. Distill only if CLAP is useful on development; teacher/student train sets kept inside respective fold, teacher soft targets never generated from held-out labels. Fixed loss blends 0.5/0.5 supervised/soft-target CE. Evaluate against identically trained non-distilled student.

Event segmentation protocol will be saved with its exact fixed parameters before any model score: all events from same WAV/fruit remain together; no manual relabeling based on predicted errors. All-event sessions are algorithmically segmented candidates, not confirmed 5–7 independent physical taps. Never duplicate a fixture to claim more taps.

## Additional data

Search public coconut maturity acoustic data with source/label/license/group evidence. Do not add images, chemistry datasets, incompatible ripeness labels or unlabeled YouTube knocks as maturity ground truth. No messages to authors without user instruction.

Acquire selected ESC50 environment noise, pinned upstream revision 33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6. Source recording groups/folds1–4 training-only background; fold5 stress-only background. This is extra NOISE data, not extra labeled coconuts. Save metadata, license and SHA256; raw WAV/model downloads stay out of Git.

## Gates and output

Require finite float32 tensors, no int8/uint8/int16 inference tensors, lossless packing roundtrip, PC numerical parity. Embedded latency/arena figures are measured on actual chip separately if a deployable candidate is selected. Calibration/rejection may reduce coverage; always report both coverage and errors, never advertise rejected fruits as correct.

Deliver updated Markdown report + models/source branch, copied to Windows Downloads, including unsuccessful experiments and limits. No target-microphone accuracy promise without target recordings.
