# CoCoNac · Firmware ESP32-S3

Bản dùng trên thiết bị nằm trong [firmware/esp32s3_resume](firmware/esp32s3_resume/README.md). Dùng thư mục này để build OTA Bluetooth, xem pin, tiến độ và kết quả từng trái. Bản 1807 giữ hai mạng FP32 và ngưỡng nhận cú của 1806. Wi-Fi tắt.

Phần bên dưới mô tả pipeline huấn luyện ban đầu. Thư mục esp32s3_coco và trình nạp BLE cũ thuộc phiên bản khác.

# CoCo — Coconut Maturity Classification On-Device

Pipeline ML & TinyML phân loại độ chín trái dừa (`premature`, `mature`, `overmature`) từ âm thanh gõ vỏ, hướng tới triển khai trực tiếp trên **ESP32-S3** với **TFLite Micro (int8)**.

## Cấu trúc thư mục

```text
CoCo/
├── configs/default.yaml                        # Tham số pipeline (audio, features, augmentation, CNN, quantization)
├── docs/coco_improved_model_architecture.drawio # Sơ đồ kiến trúc mô hình & pipeline huấn luyện (Draw.io)
├── data/
│   ├── raw/<coconut_id>/                       # WAV mono 16 kHz 16-bit (<tap_idx>_<mic>.wav)
│   ├── processed/                              # Ma trận log-mel 40x20 (.npy)
│   ├── external/                               # Caladcad et al. (Mendeley) & ESC-50 (tùy chọn)
│   └── metadata.csv                            # Metadata trái dừa & nhãn thực tế
├── src/coco/
│   ├── config.py                               # Đọc cấu hình YAML
│   ├── preprocessing.py                        # Load/resample 16 kHz, lọc high-pass 80 Hz, onset [-10ms, +190ms], chuẩn hóa [-1, 1]
│   ├── augmentation.py                         # Time shift +-10 ms, nhiễu trắng/ESC-50 20-30 dB SNR, gain +-3 dB
│   ├── features.py                             # MFCC-80 (20 MFCC + delta mean/std) & log-mel 40x20 (512 FFT, 25ms/10ms)
│   ├── datasets.py                             # Load metadata & chia train/val/test theo coconut_id (70/15/15) chống rò rỉ dữ liệu
│   ├── data_sources.py                         # Tải/parse bộ dữ liệu Caladcad et al., ESC-50, và sinh dữ liệu mô phỏng
│   ├── models/
│   │   ├── baselines.py                        # Random Forest (200 cây) & SVM (RBF) trên MFCC-80
│   │   └── cnn.py                              # Small 2D CNN (Conv3x3+BN+ReLU+MaxPool: 8-16-32, GAP, Dense) + early stopping val macro-F1
│   ├── evaluation.py                           # Accuracy, macro-F1, confusion matrix, báo cáo theo từng mic, biểu đồ
│   ├── export_tflite.py                        # Export TFLite float32 & int8 (200 rep samples), so sánh Keras vs TFLite, export C array
│   └── pipeline.py                             # Runner end-to-end
├── scripts/
│   ├── run_pipeline.py                         # Chạy toàn bộ pipeline
│   ├── predict.py                              # Dự đoán 1 file WAV bằng model Keras hoặc TFLite int8
│   └── record_tap.py                           # Ghi âm mẫu gõ dừa mới (16 kHz mono)
├── artifacts/                                  # TFLite models (.tflite) & ESP32 C arrays (esp32/model_data.h/.cc)
├── reports/                                    # Kết quả đánh giá (.json, .md) và biểu đồ (.png)
└── tests/                                      # Bộ unit & integration tests (pytest)
```

## Cài đặt & chạy

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[dev]"

# Chạy toàn bộ test (8/8 passed)
pytest -v

# Chạy full pipeline trên bộ dữ liệu Caladcad et al. (tự động tải từ Mendeley Data nếu chưa có)
python scripts/run_pipeline.py --config configs/default.yaml --dataset-mode caladcad

# Hoặc chạy chế độ fallback 2 lớp
python scripts/run_pipeline.py --config configs/default.yaml --dataset-mode local --num-classes 2
```

## Kết quả thực nghiệm trên bộ dữ liệu Caladcad et al. (127 trái / 381 bản ghi)

- **3 lớp (`premature`, `mature`, `overmature`)** — [reports/evaluation_report.md](reports/evaluation_report.md):
  - `RF (MFCC-80)`: Accuracy `0.7222`, Macro-F1 `0.4302`
  - `SVM-RBF (MFCC-80)`: Accuracy `0.6852`, Macro-F1 `0.4099`
  - `CNN Keras (float32)`: Accuracy `0.7593`, Macro-F1 `0.5655`
  - `TFLite int8`: Accuracy `0.7407`, Macro-F1 `0.5544` (`11.55 KB`, quantization drop `1.852%`)
- **Fallback 2 lớp (`immature_or_mature` vs `overmature`)** — [reports/caladcad_2class/evaluation_report.md](reports/caladcad_2class/evaluation_report.md):
  - Tap-level (`TFLite int8`): Accuracy `0.8246`, Macro-F1 `0.8074` (`11.50 KB`, quantization drop `0.000%`)
  - Fruit-level voting (`19` trái test): Accuracy `0.8947`, Macro-F1 `0.8869`

## Dự đoán trên file WAV mới

```bash
python scripts/predict.py data/raw/CAL-001/1_condenser.wav --model artifacts/model_int8.tflite
```
