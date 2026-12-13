# Antigravity takeover — 13 December 2026

This branch resumes the six public tasks of Antigravity session
99f57873-1ce4-4b6f-964e-a30d9a3463e1 (`coconac-web`). The ML source actually used
by that session was `C:\Users\Billy\Documents\coconac`. Original scripts, public
logs and firmware have been snapshotted before any takeover changes. Original
application/database/source files were not edited.

## Task accounting

| Original task | Verified takeover status |
|---|---|
| Backup/fetch dataset | Original marked done, but original backup was partial-region only. A new current16MiB backup is blocked; two esptool5.3 reads stopped at4096bytes. No takeover flash writes. Dataset available. |
| Analyze/benchmark architectures | Original results preserved. Corrected float32 comparison finished:5 architectures×3 group-disjoint outer folds, inner stopping, duplicate CAL040/041 kept together. |
| Upgrade pipeline/export int8 | Changed to float32 per user instruction. Spatial8k selected on development only. Exported F32 bytes exist in cache/output; formal export completion awaits approval after two errors. Numerical diagnosis passes when reference arithmetic is float32. Historical18-fruit test has not been opened this round. |
| Build S3 firmware | New isolated firmware source, ESP-DSP packed FFT/sparse float mel, PSRAM cache, CRC binary replay and six-placement memory protocol. Compile/link check passed using explicit DSP-test placeholder assets; not deployable candidate firmware. |
| Flash COM5/hardware verification | Blocked pending user response and a valid current16MiB flash backup. No new hardware latency/parity claims. |
| Full pytest/final reports |24 pytest passed; C++ session tests passed; native front-end replay327 recordings/948 events passed. Final hardware report remains pending. |

## Locked model comparison (development only)

| Candidate | Mean clean fruit macroF1 | Mean15dB postsegmentation-noise macroF1 |0.7clean+0.3noise | Refit epochs |
|---|---:|---:|---:|---:|
| Spatial8k |0.768398 |0.721616 |0.754363 |4 |
| Spatial5k5 |0.714745 |0.787846 |0.736676 |7 |
| DS8k |0.685413 |0.720641 |0.695982 |11 |
| Hybrid8k |0.668294 |0.660150 |0.665851 |18 |
| Hybrid5k5 |0.620411 |0.637978 |0.625681 |7 |

These are means across three small outer folds, not an independently collected
accuracy estimate. The data contain only127 fruits and strong class imbalance.
The noise test adds held-out ESC50 noise to already segmented windows; it does
not establish robust onset detection in real room noise. Neither repeated events
within a recording nor multiple recorded sides create additional independent
fruits. Previous Antigravity CV contained a duplicate crossing two outer folds,
and its historical holdout was reused to compare architectures. Its15/18 result
cannot be called independent validation of the chosen architecture.

Selection, epochs and promotion gate were written to `selection_locked.json`
before opening the historical test. Promotion requires at least14/18 fruit
accuracy, macroF1≥0.6822 and chip numerical parity. Failure does not authorize
trying the other configurations on test. Existing baseline artifacts are intact.

## Export diagnosis

A concrete-function conversion initially retained READ_VARIABLE nodes; frozen
constants remove those resource dependencies. The numerical check then found
max score difference0.0004504323 against default GPU inference, with zero changed
labels across development events. A read-only diagnosis of the same model bytes
found:

| Reference arithmetic | Max absolute score difference to TFLite float32 | Label changes |
|---|---:|---:|
| GPU default TF32 |0.0004504323 |0 |
| GPU float32, TF32 disabled |0.0000007153 |0 |
| CPU float32 |0.0000008345 |0 |

The1e-4 limit remains unchanged. Model export is paused awaiting permission to
apply the float32-reference fix, under the pasted task's two-failure rule. No
historical test is read while that step is paused.

## Native DSP verification

C++ causal-multi-event-v3 is replayed against Python over all327 development WAV:
948 events; all event counts and onset samples match; extracted float32 windows
match bit for bit. Two-real FFT/sparse mel max absolute feature error is
0.0001068115 (feature acceptance bound1e-3). Native C++ features fed through the same TFLite model change no labels on948
events, with max score error0.00000190735 (bound1e-4). ESP32 HIL is still pending. Null, NaN, silent features and silent raw PCM reject.
This ran on Windows/WSL native C++, not ESP32. Full commands/results are in
`native_frontend_parity.json`, `export_parity_diagnosis.json` and the external
training-cache logs. C++ session tests cover ownership, float cache, wrong fruit,
duplicate sequence, overflow, reset, invalid outputs and abstention at7 taps.

## Hardware blocker and recovery proposal

COM5 probe identifies ESP32-S3 rev0.2, MACa4:cb:8f:e4:78:c8,16MB flash,8MBPSRAM.
Both fresh full-read attempts stopped after4096bytes at460800/115200baud. Partial
output was renamed `.partial`; it is not a backup. Historical backups exist but
precede the Antigravity firmware/partition changes and are not a current image.
The user has been asked before another hardware attempt; firmware writes remain
blocked until a complete new16MiB image with recorded SHA256 is obtained.

Espressif issue1155 reports a similar S3 USB-JTAG read regression between old/new
stub loaders. A possible next read-only diagnostic is the ROM `--no-stub` reader
with explicit flash size, or a pinned older esptool in a separate environment.
This proposal has not been executed and does not establish the cause here.
Sources: https://github.com/espressif/esptool/issues/1155 and
https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/basic-commands.html

After backup: inspect actual partition table, build real-model firmware, compare
all54 historical recordings and every event against PC, run3 independent resets,
measure six memory placements×30 invocations, and exercise explicit3-record fruit
sessions. Default production session remains5–7 taps. No duplicate fixtures may
be presented as additional physical taps. No microphone/radio accuracy claim.


## Reviewable next change

`pending_export_fix.patch` disables TF32 for export reference checks only. It does
not retrain, change weights, relax1e-4 or open historical test before export parity
passes. The patch is saved but not applied while approval remains pending.

The syntax/link build uses a one-byte placeholder model and is deliberately
blocked from inference by `ERR placeholder_model`. Its app512656bytes is **not**
the size of the real candidate firmware. Actual compiled partition entries confirm
4MiB app0/app1,8,257,536-byte PCM data and final64KiB coredump ending at16MiB.
