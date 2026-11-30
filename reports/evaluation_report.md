# CoCo Model Pipeline Evaluation Report

- **Dataset source**: `caladcad`
- **Classes (3)**: `premature, mature, overmature`
- **Splits (fruit-grouped)**: train=273 (aug=1365, 91 fruits), val=54 (18 fruits), test=54 (18 fruits)

## Test Set Performance

| Model | Accuracy | Macro-F1 | Weighted-F1 |
| :--- | :---: | :---: | :---: |
| RF (MFCC-80) | 0.7222 | 0.4302 | 0.6876 |
| SVM-RBF (MFCC-80) | 0.6852 | 0.4099 | 0.6588 |
| CNN Keras | 0.7593 | 0.5655 | 0.7406 |
| TFLite fp32 | 0.7593 | 0.5655 | 0.7406 |
| TFLite int8 | 0.7407 | 0.5544 | 0.7257 |

## Fruit-Level Majority/Probability Aggregation (Test)

| Model | Fruits | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| CNN Keras | 18 | 0.7778 | 0.4933 |
| TFLite int8 | 18 | 0.7778 | 0.4933 |

## Per-Microphone Breakdown (Test)

### RF (MFCC-80)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 54 | 0.7222 | 0.4302 |

### SVM-RBF (MFCC-80)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 54 | 0.6852 | 0.4099 |

### CNN Keras (fp32)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 54 | 0.7593 | 0.5655 |

### CNN TFLite (int8)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 54 | 0.7407 | 0.5544 |

## Quantization & Deployment Readiness

- **CNN parameter count**: 6155
- **TFLite float32 size**: 27.12 KB (0.034 ms/sample host CPU)
- **TFLite int8 size**: 11.55 KB (0.029 ms/sample host CPU)
- **TFLite int8 activation RAM upper bound**: 14.41 KB (largest tensor: 6.25 KB)
- **Quantization accuracy drop (Keras -> int8)**: 1.852%
- **Keras vs int8 prediction agreement**: 0.9815
- **Size <= 100 KB**: `True`
- **Quantization drop <= 2%**: `True`
- **CNN int8 meets target macro-F1**: `False`
