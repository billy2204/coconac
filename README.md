# CoCo — Coconut Maturity Classification On-Device

> **ESP32-S3 · 17/12/2026** — Board đang hiện `MIC REC`. Firmware BLE 2026121706 đã build và ký, chưa nạp được vì Mac chưa thấy mạng OTA. [Xem tình trạng, kết quả kiểm thử và việc còn lại](reports/ble_audio_20261217/STATUS.md).
> Bản thu này chỉ gửi âm thanh qua Bluetooth LE và tạm tắt phân loại. Các kết quả mô hình dưới đây là số liệu nghiên cứu trước đó.

Pipeline ML & TinyML phân loại độ chín trái dừa (`premature`, `mature`, `overmature`) từ âm thanh gõ vỏ, hướng tới triển khai trực tiếp trên **ESP32-S3** với **TFLite Micro (int8)**.

## Model mới đã retrain trên Windows RTX 3070

Bản hiện tại: `artifacts/ensemble/model_int8.tflite` (38.91 KiB), ensemble 3 CNN giữ vị trí tần số,
được chọn kiến trúc qua 3 fold theo trái rồi huấn luyện trên 109 trái phát triển.
Trên 54 bản ghi / 18 trái test: accuracy **77.78%** và macro-F1 **0.6467**, so với
int8 gốc **74.07% / 0.5544**. Lượng tử hoá giữ nguyên dự đoán float32 trên test.
Fruit-level macro-F1 **0.6822**. Báo cáo: [reports/ensemble/evaluation_report.md](reports/ensemble/evaluation_report.md).

Đây là kết quả thử nghiệm trên tập test nhỏ được xem lại qua nhiều vòng phát triển;
cần tập xác nhận độc lập từ thiết bị đích, đặc biệt bổ sung trái premature.
Các model/báo cáo gốc được giữ để đối chiếu. Pipeline cũ vẫn xuất vào `artifacts/`.

Tái tạo bản ensemble trên Windows/WSL sau khi chuẩn bị dữ liệu:

```bash
MPLBACKEND=Agg .venv/bin/python scripts/cross_validate_model.py
MPLBACKEND=Agg .venv/bin/python scripts/train_ensemble.py
.venv/bin/python scripts/predict.py data/raw/CAL-001/1_condenser.wav
```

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

## Huấn luyện và lượng tử hoá trên Windows GPU

SSH từ Mac: `ssh win`, sau đó dùng `wsl -d Ubuntu`. Repo huấn luyện nằm ở `/home/billy/CoCo`.
TensorFlow GPU chạy qua WSL theo hướng dẫn https://www.tensorflow.org/install/pip.

```bash
cd ~/CoCo
uv venv --python 3.12
uv pip install -e ".[dev,gpu]"
MPLBACKEND=Agg .venv/bin/python scripts/improve_model.py
.venv/bin/pytest -q
```

`scripts/improve_model.py` yêu cầu CUDA GPU (chỉ dùng `--allow-cpu` khi chủ động chạy CPU).
Chương trình giữ nguyên split theo trái với seed 42, lưu hash WAV và danh sách split,
augment train với SNR 30–45 dB, so sánh GAP và head giữ vị trí tần số qua ba seed.
Chuẩn hoá được nhúng vào model bằng thống kê train. Chọn model theo macro-F1 validation,
hoà điểm thì chọn cross-entropy nhỏ hơn; test chỉ được mở sau khi chọn và calibration xong.

Model và config nằm ở `artifacts/improved/`; báo cáo ở `reports/improved/`.
Inference tự đọc config cạnh model:

```bash
.venv/bin/python scripts/predict.py data/raw/CAL-001/1_condenser.wav --model artifacts/improved/model_int8.tflite
```

Dữ liệu gốc chỉ có 8 trái premature (6 train, 1 validation, 1 test). Vì vậy F1 của lớp này
có độ bất định lớn. Augmentation không tăng số trái độc lập. Muốn đánh giá triển khai thực tế,
cần thu thêm trái premature và âm thanh từ microphone/thiết bị đích, giữ riêng một tập test mới.
Các cột tuổi, nước và độ dày thịt do importer gán theo lớp là giá trị minh hoạ, không phải phép đo;
model chỉ nhận âm thanh. Kích thước tensor chỉ là ước lượng, cần đo tensor arena và latency trên ESP32.

Đánh giá ổn định hơn với 3 fold theo trái trên train+validation, chọn kiến trúc theo
macro-F1 trung bình rồi refit với số epoch trung vị từ các fold:

```bash
MPLBACKEND=Agg .venv/bin/python scripts/cross_validate_model.py
```

Kết quả ở `reports/cross_validated/`, model ở `artifacts/cross_validated/`.
Tập test vẫn gồm 18 trái ban đầu. Báo cáo `reports/improved/` giữ lại lượt thử validation
đơn để minh bạch việc điểm validation cao có thể không khái quát sang test.
Môi trường Windows/WSL đã chạy được ghi trong `requirements/gpu-wsl.lock.txt`.

Để cài đúng các phiên bản đã dùng trong lần huấn luyện GPU này (Linux/WSL):
`uv pip install -r requirements/gpu-wsl.lock.txt -e .`.

## So sánh kiến trúc bổ sung

Đã so sánh CNN hiện tại với MLP phổ âm thanh, depthwise CNN và residual CNN trên cùng
3 fold theo trái, cùng augmentation và ngân sách huấn luyện. Macro-F1 CV trung bình:
CNN hiện tại `0.6824`, residual `0.6338`, MLP `0.6054`, depthwise `0.5578`.
CNN hiện tại được chọn; retrain/quantize đạt cùng accuracy `77.78%` và macro-F1 `0.6467`
trên test đã dùng trước đó. Model mặc định vẫn là `artifacts/ensemble/model_int8.tflite`.
Báo cáo: [reports/architecture_search/evaluation_report.md](reports/architecture_search/evaluation_report.md).

```bash
# Thực hiện trên Windows qua SSH, Ubuntu WSL và GPU CUDA
MPLBACKEND=Agg .venv/bin/python scripts/benchmark_architectures.py
```

Bảng CV dùng kết quả từng model đơn; bước refit dùng ensemble ba seed cố định của
kiến trúc được chọn. Không dùng ensemble đã huấn luyện trên toàn bộ development để chấm CV.
Kết quả chỉ áp dụng cho các cấu hình đã thử; không chứng minh các họ kiến trúc khác
không thể tốt hơn. Muốn xác nhận chất lượng cần dữ liệu mới từ nhiều trái và microphone đích.
