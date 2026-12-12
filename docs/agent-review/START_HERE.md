# CoCo — bàn giao codebase cho agent phân tích

> Cập nhật12/12/2026: xem [nghiên cứu robustness mới](../../reports/robust_research/REPORT.md) và [fullconfig audit](../../reports/esp32s3_fullconfig/REPORT.md). Ứng viên mới chưa được promote; board đã khôi phục baseline fullconfig. Nội dung bên dưới là snapshot bàn giao11/12.

Ngày bàn giao: 11/12/2026, múi giờ Asia/Ho_Chi_Minh. Đọc file này trước, sau đó `PROPOSAL.md`, `PLAN.md`, `AGENT_REVIEW_PROMPT.md` và `STATUS.json` cùng thư mục.

## Mục tiêu và yêu cầu đã chốt

Phân loại dừa premature / mature / overmature từ tiếng gõ, ưu tiên chính xác theo từng trái và độ ổn định ngoài thực tế. Thiết bị là ESP32-S3, 16 MB flash, 8 MB OPI PSRAM. Người dùng chấp nhận gõ 5–7 lần và chờ sau khi gõ xong. Người dùng yêu cầu tránh int8; bản hiện tại lưu model nén không mất dữ liệu, giải nén một lần rồi suy luận float32 nguyên bản. Chưa gắn micro.

Nhiệm vụ của agent nhận gói: phân tích, phản biện proposal và đề xuất thí nghiệm có thể tái lập. Không coi việc chạy đúng firmware là chứng minh phân loại đúng dừa. Không tự đổi phần cứng, firmware đang cắm, hay chạy huấn luyện chỉ vì đọc gói này; hành động tiếp theo tùy nhiệm vụ người dùng giao.

## Hai archive

- `CoCo-codebase-plan-proposal.zip`: toàn bộ file được theo dõi trong Git tại snapshot bàn giao, code web chụp từ Mac, source Python, tests, firmware, TFLite, firmware binary, báo cáo và tài liệu.
- `CoCo-reproduction-data-models.zip`: 381 WAV/127 trái cùng metadata, các checkpoint Keras và artifact nghiên cứu bị Git ignore. Giải nén đè vào cùng thư mục gốc `CoCo-agent-review/` để tái lập đánh giá.

Mỗi archive có manifest SHA-256 cho từng file; `SOURCE_SNAPSHOT.*.json` ghi revision và nguồn file. Không có `.git`, môi trường `.venv`, `node_modules`, cache xử lý, khóa/mật khẩu/chứng chỉ hay flash backup toàn bộ board. Đây là source snapshot, không phải bản sao môi trường cài sẵn. File Excel nguồn công khai không đóng gói; downloader nằm trong `src/coco/data_sources.py`.

Web hiện nằm ngoài Git tại Mac, vì vậy được đưa vào ZIP dưới dạng snapshot có manifest riêng, không giả định có trong commit. Frontend có mock/demo state và bộ giải mã BLE; chưa chứng minh kết nối xuyên suốt với firmware float32 hiện tại.

## Kết quả thật đã có

| Hạng mục | Kết quả / bằng chứng |
| --- | --- |
| Model gốc | Ensemble 3 CNN; Keras archive 453.634 byte; 19.617 tham số |
| Full float32 TFLite | 90.428 byte |
| Payload nén không mất dữ liệu | 74.932 byte; giải nén ra SHA-256 đúng model gốc |
| Test lịch sử | 54 bản ghi, 18 trái; accuracy 77,78%; macro-F1 0,6467 ở mức bản ghi |
| Theo trái | Accuracy 77,78%; macro-F1 0,6822; lớp mature đúng 2/5 trái |
| ESP32 thật | 54/54 nhãn khớp model float32 tham chiếu; sai khác score tối đa 2,38e-7 |
| Độ trễ trên chip | Khoảng 186 ms/Invoke; giải nén lúc boot 18 ms |
| RAM | Arena cấp 64 KiB, thực dùng 42.028 byte; model giải nén 90.428 byte trong PSRAM |
| Cache float32 | Tối đa 7 cửa sổ 800 float; tổng session 22.544 byte; replay 5 cửa sổ khoảng 0,93 s |
| Micro / tiếng gõ thật | Chưa đo; replay fixture không phải 5 tiếng gõ độc lập |

Bằng chứng hiện hành: `reports/esp32s3_float/evaluation_report.md`, `comparison.json`, các `serial-*.txt`. Các báo cáo `ensemble`, `architecture_search`, `cross_validated`, `improved` là lịch sử; ghi chú “chưa đo ESP32” ở đó không phải trạng thái mới nhất.

## Bản đồ code

- `src/coco/data_sources.py`: tải/import bộ Caladcad và nhánh dữ liệu mô phỏng.
- `src/coco/datasets.py`: metadata, discovery WAV, chia nhóm theo trái.
- `src/coco/preprocessing.py`, `features.py`, `augmentation.py`: onset, high-pass, chuẩn hóa, log-mel/MFCC, augmentation.
- `src/coco/models/`: CNN và các kiến trúc thay thế, RF/SVM.
- `scripts/benchmark_architectures.py`, `cross_validate_model.py`, `train_ensemble.py`: CV, refit, xuất model.
- `scripts/export_lossless_float.py`: đóng gói float32 lossless, so Keras với TFLite và xuất fixture.
- `firmware/esp32s3_float/`: firmware kiểm thử hiện tại; input/weights/output float32, giải nén vào PSRAM.
- `firmware/esp32s3_benchmark/fruit_session.h`: nguồn chuẩn của cache dùng template; alias float32 và int8 lịch sử. Bản sao trong sketch float được exporter đồng bộ.
- `tests/firmware/fruit_session_test.cpp`: test cache, trạng thái, 5→7 mẫu, reset, lỗi, ownership.
- `web/src/`: frontend React và BLE decoder; cần audit riêng tính nhất quán với firmware.

## Tái lập

Theo `AGENTS.md`, chạy implementation/training/evaluation trên Windows workstation qua SSH `win`, Ubuntu WSL, repo `/home/billy/CoCo`, RTX 3070. Mac dùng review/đồng bộ và giao tiếp USB. Nếu agent chạy ở máy khác, ghi rõ môi trường thực tế; không suy ra có quyền hoặc có kết nối workstation.

Sau khi giải nén cả hai archive vào cùng thư mục, cài Python theo `requirements/gpu-wsl.lock.txt` và editable project. Dữ liệu trong `data/raw` là WAV đã import từ dataset công khai, không phải thu từ micro ESP32.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements/gpu-wsl.lock.txt -e .
.venv/bin/python -m pytest -q
.venv/bin/python scripts/predict.py data/raw/CAL-001/1_condenser.wav --model artifacts/ensemble/model_float32.tflite
.venv/bin/python scripts/export_lossless_float.py

g++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined -g tests/firmware/fruit_session_test.cpp -o /tmp/coco-session-test
/tmp/coco-session-test
```

Exporter ghi lại artifact và gọi đánh giá trên test lịch sử; chỉ chạy để tái lập sau khi cấu hình đã cố định. Không dùng kết quả đó để dò lựa chọn model/ngưỡng. Cài dependency `[dev]` nếu pytest chưa có; câu lệnh này là hướng dẫn, không khẳng định toàn bộ pytest được chạy lại trong lượt đóng gói.

Web: `cd web && npm ci && npm run build`. Firmware: đọc `firmware/esp32s3_float/README.md`; PowerShell build script đang chứa đường dẫn scratch Windows của phiên trước, cần điều chỉnh khi chạy ở máy khác. ZIP source không có `.git`, nên script build archive cần chạy trong checkout Git, không phải thư mục đã giải nén.

## Các bẫy dữ liệu phải đọc

- Bộ hiện tại chỉ có 8 trái premature / 36 mature / 83 overmature; test chỉ có 1 trái premature.
- Test cũ đã được xem lại qua nhiều vòng; không còn là phép xác nhận độc lập cho việc dò model tiếp theo.
- Ensemble đã refit trên 109 trái development gồm train + validation cũ; không dùng validation cũ để hiệu chỉnh độ tin cậy cho chính ensemble này.
- Các trường tuổi, nước và độ dày thịt do importer gán theo lớp là giá trị minh họa, không phải phép đo. Không dùng chúng làm feature hay ground truth phụ.
- Augmentation / synthetic audio không tạo thêm trái độc lập. Nhánh fallback mô phỏng không được dùng để công bố chất lượng dữ liệu thật.
- Các WAV hiện dài 3 s, trong khi pipeline chọn một cửa sổ 200 ms. Agent cần kiểm tra có bỏ sót tiếng gõ hoặc phần suy giảm âm quan trọng không; chưa mặc định rằng mọi đoạn trong WAV là tiếng gõ hợp lệ.
