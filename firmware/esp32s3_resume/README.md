# Float32 takeover firmware

See [current firmware](../../reports/robust_s3/REPORT.md) and Safari update instructions in [OTA](../../reports/ota/REPORT.md). The signed .ota.bin includes a 128-byte wrapper and must never be flashed directly with esptool.


Experimental serial replay firmware for ESP32-S3 QFN56 rev0.2, 16MiB flash,
8MiB OPI PSRAM and 240MHz. INMP441 input is implemented in `audio_input.h`;
see `I2S_INPUT.md` for GPIO42/40/41, DMA ownership and actual signal measurements.
See [nRF Connect and Wi-Fi microphone](NRF_MONITOR.md) for the 0.1.1 build, private key setup and checks. BLE exposes device information, battery notifications and Nordic UART status queries.

The detector is **causal-multi-event-v3**, rather than the former approximate
zero-phase filter: PCM16 /32768 -> two causal float32 SOS -> sequential RMS80,
hop16 -> scipy-compatible height/distance/prominence selection -> at most four
chronological events -> backtrack40ms -> 10ms before/190ms after -> peak normalize.
Log-mel is 40x20, 16kHz, FFT512, periodic Hann400, hop160, constant centered
padding, Slaney80..candidate fmax, power2 and natural log(x+1e-6).

ESP-DSP performs ten complex FFTs for twenty real frames. Sparse float32 mel
weights skip zero bins. Integer metadata, CRC and PCM16 are transport/indexing;
model weights, activations and scores are float32. ESP-NN integer performance
claims do not apply. Native C++ parity is separate from measured chip parity.

`assets.*` are generated only after a verified model export. Both the raw F32
model and its losslessly packed copy are included **for the memory matrix**.
Consequently the benchmark app flash size includes both copies. Default runtime
weights are decompressed into PSRAM and SHA256 checked. This build does not claim
its flash occupancy is only the packed model size. A production build can omit
the raw copy after the flash/PSRAM/internal measurements are complete.

Raw/filter buffers and the immutable seven-window feature cache use PSRAM.
Aligned FFT buffers use internal memory. Spatial8k reserves 96 KiB in PSRAM so the radio stacks can use internal RAM. The original frequency
ensemble has a separate 64 KiB PSRAM arena. Both report actual use. `MEM 0/1/2 0/1` selects weights flash/PSRAM/internal and arena
internal/PSRAM. Allocation failures emit an error; no class is emitted.

## Commands

115200 USB CDC, ASCII command ending LF followed by exact binary payload when
`SEND` is acknowledged. Send at most512bytes at a time and wait for `ACK n`
(cumulative bytes received) before the next block. Both USB queues reserve8192bytes;
the ACK is the flow-control guarantee. CRC32IEEE is eight hexadecimal digits over payload.
All integers/floats in payload are little-endian. No firmware writes are possible
through this protocol.

- `INFO`: identity, flash/PSRAM/CPU, app/headroom/heap/stack. Battery unknown.
- `FEAT id 3200 crc`:800 float32 log-mel values, then RESULT.
- `CUT id 12800 crc`:3200 float32 normalized waveform samples, then FEATURE
  header,3200 binary bytes,LF and RESULT.
- `RAW id bytes crc`:80..48000 PCM16 samples. Each detected event returns FEATURE
  and RESULT with onset. DONE terminates the recording. Detection time is reported
  separately and included in each event's DSP field; do not sum it multiple times.
- `WAVEADD id sequence 12800 crc`: log-mel on chip, cache owned float32 features,
  return QUEUED with DSP time. END performs inference afterward.
- `BEGIN id`, `ADD id sequence 3200 crc`, `END id`: default5..7 taps, owned feature
  cache, strictly increasing sequence, no reuse of already processed scores.
- `RESUME id`: add up to two new taps if five were uncertain. Seven still uncertain
  yields class−1. `CANCEL` clears the session.
- `BEGIN_TEST id`: explicit min3 functional fixture mode. It does not constitute
  measurement of five/seven physical taps. `BEGIN` restores the default policy.

Consensus thresholds .65 score/.20 margin/.80 agreement are engineering defaults,
not calibrated correctness probabilities. Inference/CRC/NaN/allocation/hash errors
emit ERR with no classification. I2S is configured for the user-supplied pins and starts at boot; no radio is configured.

Generate fixtures and run the native Windows client only after the firmware has
been built and flashed following a valid current full16MiB backup:

```sh
.venv/bin/python scripts/generate_resume_assets.py
.venv/bin/python scripts/verify_resume_native.py
.venv/bin/python scripts/create_resume_hil_fixtures.py
```

Copy this sketch into `%USERPROFILE%\CoCo-resume\esp32s3_resume` and invoke
`build-windows.ps1`. Native Windows Python then runs:

```powershell
python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset1
```

Repeat after three independent resets. The client compares every historical
recording and event, three-record fruit sessions and six memory placements with
30 Invokes each. It cannot substitute predicted labels for ground-truth accuracy.
The 4MiB OTA slots and PCM data partition total16MiB; compare the actual current
partition table before flashing. Never assume Antigravity's `huge_app` layout is
this layout. The build script compiles only and does not flash.

## Fault injection and verification limits

`FAULT HASH` flips the computed comparison hash to exercise the fail-closed hash
branch; it does not alter stored model weights. `FAULT ZLIB` supplies only the
first half of the packed stream to the real decompressor. `FAULT ALLOC` injects
a null arena allocation; it does not deliberately exhaust the operating heap.
All disable inference until a successful `MEM` initialization. No result label
is emitted for these faults. The client also sends actual malformed CRC, NaN
features, silent CUT/RAW, wrong fruit/duplicate/overflow and cancel commands.

`--reset` uses esptool's USB-aware hard reset, waits for the boot SHA/READY, then
runs replay. Run it three times for independent-reset evidence. An allocation
failure in a memory-matrix cell is explicitly recorded as unsupported, with no
fabricated timing. Do not treat the six-cell matrix as fully measured if any
cell cannot allocate. RESUME correctness is covered by C++ state tests; reset2 additionally arms a
queued session before hardware reset and checks that it cannot be finished afterward.

## Live fruit session

Use `scripts/live_fruit.py --port PORT --fruit ID` with pyserial, or send the
following LF-terminated commands. See `reports/dual_core/REPORT.md` for current measurements.

- `LIVE BEGIN id` marks the start cursor after microphone warm-up. Use a positive
  32-bit ID. Keep 500 ms quiet at both ends of each 0.4–20 second segment.
- `LIVE END id` snapshots just that range from the 30-second ring. The model
  owner filters full 24-bit audio, checks RMS peaks, applies the learned
  spectral veto and enqueues valid log-mel features. Fewer than five produce
  class -1 without invoking the maturity network. The result reports accepted
  tap count, rejection reasons, agreement, and timings.
- `LIVE MORE id` resumes only an incomplete or uncertain session with more=1.
  Keep the same fruit. Only newly added features need inference. Seven valid
  windows end the session even if the result remains uncertain.
- `CANCEL` clears state. While recording or awaiting more taps, replay, memory
  changes and mic control are blocked. Capture gaps, overwritten ranges, over
  seven temporal candidates per segment or over seven accepted taps in total
  abort without a class. A too-short segment stays open for a later END.
- `TAPCHECK id bytes crc` takes 0.4–3 seconds of PCM16 using the usual ACK
  framing and returns peak positions and count passing the spectral veto. It
  cannot enqueue data or invoke the maturity model. RAW keeps legacy behavior.

## Dual-core inference

The default LIVE path uses Spatial8k on CPU 1 and the full three-member frequency
ensemble on CPU 0. Both use the same causal 40 × 20 float32 features. The original
model was trained on hybrid preprocessing, so its old accuracy does not transfer
automatically. Each model verifies its own SHA-256 and runs in a separate arena.
The application task owns the spatial interpreter and session, dispatches one
immutable input copy to the worker and waits for completion. The worker only
touches its own interpreter during inference. I2S RX priority 4 preempts the
priority 2 inference worker. Missing worker, timeout, bad scores or failure of
either network prevent a live label. A timed-out worker requires a board reset.

Spatial8k must satisfy the existing minimum tap, score, margin and within-fruit
agreement limits. Its mean winner must also be the unique mean winner of the
original ensemble. Disagreement requests more taps up to capacity, then abstains.
Legacy diagnostic FEAT, CUT, RAW, END and MIC BENCH still use Spatial8k alone.

- PAIRSTAT reports worker readiness, per-model arena usage, heap, worker stack
  and actual CPU IDs. CPU ID 99 means no jobs since reset.
- PAIR id parallel 3200 crc accepts a single feature using the normal ACK scheme.
  Use 0 for sequential and 1 for parallel. Each returns both probabilities and
  separate invocation and wall times.
- PAIR_END id finishes a diagnostic BEGIN/ADD session using the same dual scorer
  as LIVE. A conflict can be continued with RESUME. Never mix END and PAIR_END
  within one session.
- MEM 1 0 is the default Spatial8k weight and arena placement. MEM changes reset
  the session. Legacy weights always use PSRAM.
