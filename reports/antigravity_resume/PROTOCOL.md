# Resume Antigravity six steps — 13/12/2026

Original session99f57873-1ce4-4b6f-964e-a30d9a3463e1 is limit-blocked/idle. Original6item list and raw outputs were snapshotted outsideGit. Do not edit Antigravity databases or pretend to resume its quota. Continue implementation in /home/billy/CoCo on a dedicated branch and keep the Windows clone/scratch intact.

Precision remainsFLOAT32 per user's explicit requirement. Keep inheritedint8 results as historical evidence only. Do not compare their ESP-NN integer timings as float32 timings.

## Fixed resumed experiment

Use canonical381PCM16 WAVs/127fruit IDs; original109development fruit IDs/327recordings,18historical test fruit IDs/54recordings. No new physical taps or microphone capture. CAL040/041 identical-WAV components are one split group. Reuse the3outer development folds in reports/portable_training/folds.json; inner20%group-stratified seed73+fold. Check SHA/fruit isolation before fit. Test is historically reused and not independent confirmation; never select on it.

Declare a new reproducible causal16kHz multi-event frontend: float32 Butterworth4/80Hz zero-state per clip; sequentialRMS80/hop16; scipy find_peaks height25%max/prominence18%max/distance320ms, top4peaks, backtrack up to40ms to15%localpeak;10ms pre190ms post; peak normalize. Export exact same detector/filter contract to chip, no claim that the inherited approximate sosfiltfilt is SciPy-identical.

Finite5candidates: SpatialCNN{8k,5.5k}, HybridSpatial{8k,5.5k}, SpatialDSCNN8k. All input40x20 logmel FFT512/Hann400/hop160, Slaney80..fmax, constant padding, natural log+1e-6. Train-only capped class-aware augment3base/max10 extra views, shift10ms, SNR18..32, gain3dB, spec mask4frequency/2time withp0.55. RealESC50 trainnoise may be used; stress noise source groups stay out of augmentation. Equal fruit/class sample weighting, mean/std from train embedded in model. Original class-derived age/water/meat not features.

Select epochs from innerfruit macroF1(patience15,max80), refit outer train with locked epochs. Score0.7cleanfruitF1+0.3fixed15dBnoise fruitF1. Mean probabilities over algorithmic event windows; not confirmed5–7hand taps. Median chosen epochs refit full109development, seed42; no model search after a single final historical evaluation this round. Compare historical result honestly to the77.78%/macroF10.6822 originalfloat32 baseline, no reuse of83.33%as independent test evidence.

Exportfloat32 with fixedbatch1, validate all tensor dtypes, lossless pack, Keras/TFLite parity. Preserve all old artifacts. No required speed threshold; accuracy first.

## Remaining engineering

- Recover and integrate original architecture/DSP ideas into tested source; no hidden scratch-only deliverable.
- Build fresh float32 firmware with actual DSP/math contracts, hash-checked weights, no fabricated battery/microphone data, failclosed inference.
- Verify knownMACa4:cb:8f:e4:78:c8/rev0.2/16MiBflash/8MiBPSRAM, save full current16MiB before writes, inspect actual partitions before selecting flash offsets. Do not replace partitions to guess an Arduino menu.
- COM5 HIL must match model hash/reference pair: all54recordings and actual candidate windows, rawPCM frontend parity plus cutPCM/feature vectors;3resets, finite outputs, ≥30timings, bounded5–7feature queue/session function tests. Never replay one sample and call it independent tap accuracy.
- Full pytest, firmware/session/protocol tests and report source/hash/limits; archive and push branch, copy oneMarkdown+code/model package to WindowsDownloads. Keep raw audio/flashbackup/checkpoints outGit.

Promotion gate fixed before test: candidate needs at least14/18historicalfruit accuracy and macroF1≥0.6822 plus hardware numeric parity. If this fails, label it experimental and retain a verifiedfloat32 baseline; do not choose another candidate from test. No actual microphone test requested in this resumed task.
