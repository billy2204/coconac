# Improved CoCo evaluation

Selected on validation: `spectral_seed73` (macro-F1 0.8610).

| Model | Test accuracy | Macro-F1 |
|---|---:|---:|
| Keras | 0.7222 | 0.5302 |
| TFLite float32 | 0.7222 | 0.5302 |
| TFLite int8 | 0.7222 | 0.5302 |
| Reference Keras | 0.7593 | 0.5655 |
| Reference int8 | 0.7407 | 0.5544 |

Full int8: 21.59 KiB; accuracy drop 0.000 percentage points.
Operators: ADD, CONV_2D, DELEGATE, FULLY_CONNECTED, MAX_POOL_2D, MUL, PACK, RESHAPE, SHAPE, SOFTMAX, STRIDED_SLICE.

Trained on Windows RTX 3070 through Ubuntu WSL. Calibration uses training recordings only.

Only 8 premature fruits; one in validation and one in test.
Single dataset/microphone; no measured ESP32 latency or tensor arena.
Augmentations are not additional independent fruits.
