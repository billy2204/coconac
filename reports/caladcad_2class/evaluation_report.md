# CoCo Model Pipeline Evaluation Report

- **Dataset source**: `local`
- **Classes (2)**: `immature_or_mature, overmature`
- **Splits (fruit-grouped)**: train=267 (aug=1335, 89 fruits), val=57 (19 fruits), test=57 (19 fruits)

## Test Set Performance

| Model | Accuracy | Macro-F1 | Weighted-F1 |
| :--- | :---: | :---: | :---: |
| RF (MFCC-80) | 0.7719 | 0.7320 | 0.7592 |
| SVM-RBF (MFCC-80) | 0.7719 | 0.7399 | 0.7639 |
| CNN Keras | 0.8246 | 0.8074 | 0.8225 |
| TFLite fp32 | 0.8246 | 0.8074 | 0.8225 |
| TFLite int8 | 0.8246 | 0.8074 | 0.8225 |

## Fruit-Level Majority/Probability Aggregation (Test)

| Model | Fruits | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| CNN Keras | 19 | 0.8947 | 0.8869 |
| TFLite int8 | 19 | 0.8947 | 0.8869 |

## Per-Microphone Breakdown (Test)

### RF (MFCC-80)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 57 | 0.7719 | 0.7320 |

### SVM-RBF (MFCC-80)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 57 | 0.7719 | 0.7399 |

### CNN Keras (fp32)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 57 | 0.8246 | 0.8074 |

### CNN TFLite (int8)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 57 | 0.8246 | 0.8074 |

## Quantization & Deployment Readiness

- **CNN parameter count**: 6122
- **TFLite float32 size**: 26.99 KB (0.021 ms/sample host CPU)
- **TFLite int8 size**: 11.50 KB (0.025 ms/sample host CPU)
- **TFLite int8 activation RAM upper bound**: 14.41 KB (largest tensor: 6.25 KB)
- **Quantization accuracy drop (Keras -> int8)**: 0.000%
- **Keras vs int8 prediction agreement**: 1.0000
- **Size <= 100 KB**: `True`
- **Quantization drop <= 2%**: `True`
- **CNN int8 meets target macro-F1**: `False`
