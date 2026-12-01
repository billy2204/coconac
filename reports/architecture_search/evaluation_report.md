# Architecture comparison

Selected frequency_cnn; mean grouped CV macro-F1 0.6824; refit 22 epochs at seeds 42, 17, 73.

| Architecture | Mean CV macro-F1 |
|---|---:|
| frequency_cnn | 0.6824 |
| spectral_mlp | 0.6054 |
| depthwise_cnn | 0.5578 |
| residual_cnn | 0.6338 |

| Model | Test accuracy | Test macro-F1 |
|---|---:|---:|
| Keras | 0.7778 | 0.6467 |
| TFLite float32 | 0.7778 | 0.6467 |
| TFLite int8 | 0.7778 | 0.6467 |
| Current ensemble int8 | 0.7778 | 0.6467 |

Int8 39.52 KiB; 19617 parameters; macro-F1 quantization drop 0.0000.
Checks: {'integer_only': True, 'flash_under_100kib': True, 'accuracy_drop_under_2pp': True, 'macro_f1_drop_under_002': True, 'improves_current_macro_f1': False}

Exploratory historical test reused across model development; external confirmation needed.
Only one premature fruit in test; 18 fruits and 54 recordings total.
No measured ESP32 latency or arena requirement.
