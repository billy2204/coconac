# CoCo Model Pipeline Evaluation Report

- **Dataset source**: `caladcad`
- **Classes (3)**: `premature, mature, overmature`
- **Splits (fruit-grouped)**: train=273 (aug=5682, 91 fruits), val=54 (18 fruits), test=54 (18 fruits)

## Test Set Performance

| Model | Accuracy | Macro-F1 | Weighted-F1 |
| :--- | :---: | :---: | :---: |
| RF (MFCC-80) | 0.7051 | 0.5330 | 0.6788 |
| SVM-RBF (MFCC-80) | 0.6859 | 0.4107 | 0.6504 |
| CNN Keras | 0.6859 | 0.5534 | 0.6970 |
| TFLite fp32 | 0.6859 | 0.5534 | 0.6970 |
| TFLite int8 | 0.6795 | 0.5480 | 0.6926 |

## Fruit-Level Majority/Probability Aggregation (Test)

| Model | Fruits | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| CNN Keras | 18 | 0.7222 | 0.5378 |
| TFLite int8 | 18 | 0.7222 | 0.5378 |

## Per-Microphone Breakdown (Test)

### RF (MFCC-80)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 156 | 0.7051 | 0.5330 |

### SVM-RBF (MFCC-80)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 156 | 0.6859 | 0.4107 |

### CNN Keras (fp32)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 156 | 0.6859 | 0.5534 |

### CNN TFLite (int8)
| Mic | Samples | Accuracy | Macro-F1 |
| :--- | :---: | :---: | :---: |
| condenser | 156 | 0.6795 | 0.5480 |

## Quantization & Deployment Readiness

- **CNN parameter count**: 21171
- **TFLite float32 size**: 86.73 KB (0.036 ms/sample host CPU)
- **TFLite int8 size**: 28.63 KB (0.033 ms/sample host CPU)
- **TFLite int8 activation RAM upper bound**: 24.46 KB (largest tensor: 12.50 KB)
- **Quantization accuracy drop (Keras -> int8)**: 0.641%
- **Keras vs int8 prediction agreement**: 0.9936
- **Size <= 100 KB**: `True`
- **Quantization drop <= 2%**: `True`
- **CNN int8 meets target macro-F1**: `False`
