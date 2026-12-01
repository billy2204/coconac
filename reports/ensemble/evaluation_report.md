# CoCo frequency ensemble

CV-selected `frequency`; 3 fixed seeds, 23 refit epochs on 109 development fruits.

| Model | Accuracy | Macro-F1 |
|---|---:|---:|
| Keras | 0.7778 | 0.6467 |
| TFLite float32 | 0.7778 | 0.6467 |
| TFLite int8 | 0.7778 | 0.6467 |
| Reference int8 | 0.7407 | 0.5544 |

Int8: 38.91 KiB; accuracy drop 0.000 percentage points; macro-F1 drop 0.0000.
Fruit-level accuracy 0.7778, macro-F1 0.6822.

Acceptance checks: {'full_integer': True, 'flash_under_100kib': True, 'accuracy_drop_under_2pp': True, 'macro_f1_drop_under_002': True, 'improves_reference_macro_f1': True}

Only 8 premature fruits, one in test.
Test reused across exploratory iterations; external confirmation set is required.
No new independent labeled fruit data; augmentation is train only.
No ESP32 timing or tensor arena measured.
