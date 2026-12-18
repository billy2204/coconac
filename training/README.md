# Huấn luyện và kiểm tra âm thanh CoCoNac

Chạy các lệnh dưới đây từ thư mục `training/`. Mã thu âm dùng macOS và USB. Mã huấn luyện chạy trên Linux hoặc WSL với Python 3.12 và trình biên dịch C++17. Các công cụ âm thanh cần PortAudio. Khi chỉ huấn luyện, không cần mở micro hay cắm thiết bị.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

## Kiểm tra hai micro

[Mic trên ESP32-S3](../hardware/firmware/esp32s3_resume/audio_input.h) dùng I2S kênh trái, 16 kHz, 24 bit trong mỗi từ 32 bit. BCLK ở GPIO 42, WS ở 40 và DIN ở 41. [Mã UART](../hardware/firmware/esp32s3_resume/esp32s3_resume.ino) cung cấp `INFO`, `MICSTAT` và `MIC READ`.

Trên Mac, liệt kê các đầu vào và cổng USB. Đặt biến `BOARD_MAC` bằng địa chỉ MAC của đúng ESP32-S3, dạng sáu cặp hex ngăn cách bằng dấu hai chấm. Nếu bỏ `--mic`, chương trình dùng đầu vào mặc định.

```sh
python -m sounddevice
python -m serial.tools.list_ports -v
python -m scripts.check_mics --mac "$BOARD_MAC" --mic "MacBook Air Microphone"
```

Lệnh trên kiểm tra cấu hình đầu vào của Mac và đối chiếu bộ đếm I2S trong hai lần đọc. Để kiểm tra âm thanh, thêm `--record` cùng một thư mục mới. Hai mic sẽ thu trong 6 giây. Gõ sau giây đầu tiên. Dùng `--folder` để kiểm tra lại bản thu mà không mở thiết bị.

```sh
python -m scripts.check_mics --mac "$BOARD_MAC" --record recordings/check-01
python -m scripts.check_mics --folder recordings/check-01
```

Công cụ đối chiếu SHA-256, CRC của dữ liệu I2S nếu có, độ lệch thời gian, tương quan đường bao, mức RMS, đỉnh tín hiệu, lệch DC và số mẫu chạm biên. Tín hiệu im lặng không đủ để căn thời gian. Tương quan từ 0,5 cho biết hai đoạn có thể căn chỉnh theo tiêu chí của bộ thu. Giá trị này không đo độ chính xác phân loại.

## Thu và xử lý dữ liệu

Mỗi trái vật lý dùng một ID ổn định. Chỉ đổi ID khi đổi trái. Dùng một thư mục mới cho mỗi đợt thu. Nhãn độc lập với dự đoán của máy đo.

```sh
python -m scripts.record_field_series --mac "$BOARD_MAC" --fruit C001 --label premature --count 2 --out recordings/field/C001
python -m scripts.prepare_field_dataset recordings/field runs/field
```

Nhãn hợp lệ gồm `premature`, `mature` và `overmature`. Dùng `scripts.analyze_field_taps` với đường dẫn đến thư mục chứa một cặp WAV và `fruit.json` để kiểm tra từng phiên. Dùng `scripts.audit_i2s_snapshot` với thư mục chứa `capture.s32le` và `serial.log` để kiểm tra riêng khung PCM và xuất WAV 24 bit.

Để lặp lại quy trình bảy trái, chuẩn bị bốn trái non rồi ba trái già theo đúng thứ tự. Chương trình thu 20 cú mỗi trái và lưu danh sách cú được chọn. Mỗi lần chạy lại trên cùng thư mục sẽ tiếp tục từ phần còn thiếu.

```sh
python -m scripts.record_seven recordings/seven --mac "$BOARD_MAC"
python -m scripts.diagnose_seven recordings/seven
```

Mic Mac cung cấp mốc thời gian. Đặc trưng huấn luyện lấy từ ESP32 sau khi lọc thông cao 80 Hz, tách cửa sổ 200 ms gồm 10 ms trước và 190 ms sau điểm bắt đầu, rồi chuẩn hóa theo đỉnh. Mỗi cửa sổ cho một ma trận log-Mel 40 × 20. Hai công cụ `compare_seven_gates` và `tune_seven_gates` dùng lại mã C++ của thiết bị để phân tích nhật ký và ngưỡng của đợt thu gốc. Chúng kiểm tra số mốc UART và cấu hình cũ trước khi so sánh.

## Dữ liệu có sẵn

[Bộ dữ liệu](../datasets/coconut27/README.md) có 140 cú gõ thật từ 7 trái. Lệnh sau tạo lại 27 nhóm trong `runs/coconut27/`. Có 400 hàng lấy mẫu lại, tổng cộng 540 hàng. Các bản sao giữ ID của trái gốc. Hai lệnh huấn luyện bên dưới chỉ đọc 140 hàng gốc, đối chiếu tệp kê khai và chia tập theo trái.

```sh
python -m scripts.build_coconut27
```

## Tinh chỉnh hai mô hình FP32

Tải nhánh chứa trọng số trước lần tinh chỉnh đầu tiên nếu chưa có trong bản sao Git. Lệnh này không đổi nhánh làm việc. Mã đọc hai mảng nén từ commit `8951221` và kiểm tra SHA-256 từng mô hình. Khi chạy ngoại tuyến có thể dùng `--base-dir` trỏ đến thư mục chứa `assets.cpp` và `legacy_weights.h` của bản đó.

```sh
git fetch origin feature/s3-ble-audio-20261217
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m scripts.train_seven runs/fit-01
```

Để xử lý từ các cặp WAV đã thu thay cho ma trận trong repo, thêm `--recordings recordings/seven`. Giữ nguyên tên thư mục được dùng khi thu vì ID trong tệp chọn mẫu có chứa tên đó.

Mỗi lượt kiểm tra chéo giữ lại một trái non và một trái già. Có 12 cặp. Mã cố định phần trích đặc trưng, tối ưu hai lớp cuối, rồi huấn luyện lại trên cả bảy trái để xuất `net0.tflite` và `net1.tflite`. Đối chiếu dự đoán sau khi nén và giải nén trước khi lưu. Đọc mục `out_of_fold_mean` trong `summary.json` để xem kết quả ngoài tập huấn luyện từng lượt. Mục `refit` dùng chính dữ liệu đã học. Phần phát lại C++ kiểm tra quyết định sau năm cú, không mô phỏng toàn bộ quá trình thu trực tiếp.

## Huấn luyện CNN từ đầu

```sh
python -m scripts.train_cnn --model spatial runs/spatial-01
python -m scripts.train_cnn --model ds runs/ds-01
```

Hai lệnh này dùng các kiến trúc Spatial8k và DS8k cho bài toán hai lớp vì dữ liệu hiện có chỉ gồm non và già. Tệp `training.json` ghi ánh xạ nhãn và ID của các trái dùng để kiểm định. Mô hình Keras hai lớp không thể thay trực tiếp bộ phân loại ba lớp trong firmware.

Các thư mục đầu ra của lượt huấn luyện phải mới. Bản thu và kết quả huấn luyện được giữ cục bộ. Không có lệnh nào trong quy trình này nạp firmware.
