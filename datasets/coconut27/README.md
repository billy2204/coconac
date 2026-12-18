# CoCoNac coconut dataset expanded by bootstrap sampling

This release contains 540 feature rows arranged in 27 groups of 20 taps each. The underlying observations are 140 selected taps from seven physical coconuts recorded on 18 December 2026. Twenty additional groups contain 400 bootstrap samples drawn with replacement from those observations.

There are still seven independent measured coconuts. No new sound was recorded and no new fruit was measured to produce this release. The BOOT groups are artificial copies. They do not correspond to the additional twenty physical coconuts mentioned in the project report. No accuracy is estimated for those twenty coconuts here.

| Class | Observed coconuts | Bootstrap groups | Total groups | Feature rows |
| --- | ---: | ---: | ---: | ---: |
| Young (premature, label 0) | 4 | 10 | 14 | 280 |
| Old (overmature, label 2) | 3 | 10 | 13 | 260 |
| Total | 7 | 20 | 27 | 540 |

The local pilot has no examples of the middle maturity class (label 1). Labels were supplied by the operator. This collection does not provide independently verified flesh measurements. All young coconuts were recorded before the old coconuts, so recording order may affect the results.

## Files

- `source/observed_logmel.npz` contains the original 140 log-Mel matrices and physical fruit IDs. It is byte-identical to the locally recorded pilot feature archive.
- `source/observed_taps.csv` traces each original feature to its physical coconut and original PCM window SHA-256. Only metadata required for lineage is included.
- `features.npz` contains all 540 feature matrices, labels and source indices. Its `group` field retains the original seven physical IDs. `sample_group` names the 27 display groups. `is_synthetic` flags resampled rows.
- `taps.csv` provides complete row lineage. `split_group_id` and `source_fruit_id` always refer to the original physical coconut.
- `groups.csv` describes the 27 groups, their class and their source coconut.
- `summary.json` records the seed, counts, source checksums and evaluation guidance. Performance metrics are unset.

Each matrix is float32 with shape 40 frequency bands by 20 time frames. The input was a 200 ms tap captured by the ESP32-S3 microphone at 16 kHz, with an 80 Hz high-pass filter and peak normalisation before feature extraction. The Mac microphone was used for timing. This release includes features, without raw audio.

## Reproduce

Use Python with NumPy installed. From the repository root, run

```sh
cd training
python3 -m scripts.build_coconut27
```

The output is written to `training/runs/coconut27/`. See the [training guide](../../training/README.md) for microphone checks and model fitting. The default seed is 20261218. Original groups retain all twenty original taps in order. Ten extra groups per class cycle through source coconuts of that class, then sample twenty taps from that coconut with replacement. This is bootstrap resampling, so rows may repeat and the diversity of the source collection is unchanged. `source_index` selects the original feature row for every output row.

## Training and evaluation

Choose training and evaluation coconuts using `source_fruit_id` before resampling. Generate bootstrap samples only from the training coconuts inside each fold. Evaluate on the original observed rows from held-out coconuts. The published expanded archive is a reproducible resampling example, not a pre-made train/test split.

Splitting by `sample_group` leaks samples of the same physical coconut across sets. `group` in the NPZ and `split_group_id` in the CSV preserve the seven source coconut IDs to support grouping by physical fruit. Bootstrap copies must stay with their source coconut.

The branch does not retrain firmware or change the observed 122/140 pilot accuracy. Repetition does not establish accuracy on new fruit. More independent labelled fruit and background recordings are required to measure generalisation and false triggers.
