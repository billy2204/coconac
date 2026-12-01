# Grouped cross-validation and refit

Selected `frequency` by mean macro-F1 across 3 grouped development folds; refit 23 epochs on 109 fruits.

| Model | Test accuracy | Test macro-F1 |
|---|---:|---:|
| Keras | 0.7778 | 0.6171 |
| TFLite float32 | 0.7778 | 0.6171 |
| TFLite int8 | 0.7593 | 0.4772 |
| Reference int8 | 0.7407 | 0.5544 |

Int8: 13.58 KiB; drop 1.852 percentage points.
Fruit aggregation: accuracy 0.7778, macro-F1 0.4933.

The frozen test has only 18 fruits and one premature fruit. Results need independent device recordings.
First single-validation search is retained in reports/improved; its high validation F1 did not generalize.
CV and refit run on Windows RTX 3070 via WSL. No new independent labeled data added.
