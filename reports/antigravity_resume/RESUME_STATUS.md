# CoCo trên ESP32-S3 · 15/12/2026

**Đã xác nhận thu được tín hiệu nền từ INMP441 trong khi chạy mô hình float32.**
Trên 18 trái của tập kiểm tra cũ, mô hình dự đoán đúng 14 trái, ngang bản gốc.
Riêng lớp mature chỉ đúng 2/5. Chưa có tiếng gõ tay trên trái có nhãn từ micro này
để kết luận về độ chính xác thực tế.

## Hai lần thu tín hiệu thật

ESP32-S3 dùng Arduino-ESP32 3.3.10 và `ESP_I2S.h` ở chế độ master RX, chuẩn
Philips, 16 kHz, kênh trái. BCLK nối GPIO 42, WS nối GPIO 40 và DIN nối GPIO 41.
DMA trên lõi 0 ghi 480.000 mẫu vào bộ đệm vòng 30 giây trong PSRAM.
Lõi 1 chạy mô hình. Khi bật nguồn, board tự thu và ghi đè mẫu cũ trong RAM.

| Ngày và máy đọc USB | Mẫu | RMS (dBFS) | Đỉnh (dBFS) | Mẫu bằng 0 | Mẫu bão hòa |
|---|---:|---:|---:|---:|---:|
| 14/12 · Windows COM5 | 48000 | -35.04 | -22.59 | 0 | 0 |
| 15/12 · Mac /dev/cu.usbmodem101 | 48000 | -62.14 | -51.46 | 5 | 0 |

Cả hai tệp WAV 24 bit dài 3 giây giữ nguyên 24 bit cao của từng slot 32 bit.
Mẫu thứ hai có tối đa 1 mẫu bằng 0 liên tiếp. Trong ba lượt kiểm tra dài
trước đó, số mẫu bằng 0 thay đổi giữa các lượt. Chỉ có bộ đếm tổng cho các lượt
này nên chưa xác định được nguyên nhân hay độ dài các đoạn yên lặng.
Chênh lệch mức nền chưa đủ để kết luận về độ nhạy hoặc tỷ lệ tín hiệu trên nhiễu.

Trong lúc chip chạy 30 lần suy luận trên đặc trưng đã biết, bộ đếm tăng khoảng
16006 mẫu/giây, trung bình 129.2 ms/lần suy luận.
Bộ đếm cập nhật theo khối 256 mẫu. Cả hai lần thu đều không báo tràn DMA hay lỗi đọc.
Dữ liệu nền được lưu riêng, không gán nhãn hoặc đưa vào tập huấn luyện.

## Sáu bước tiếp quản phiên Antigravity

1. Sao lưu đủ 16 MiB flash trước khi ghi bằng ROM `--no-stub`. SHA-256 của bản sao là
   `adcfc6a51f33398c57669923d6618495f04325aa10400186e27f288e7b89222a`.
2. So sánh 5 cấu hình qua 3 lượt chia nhóm theo trái. Chọn số epoch bằng tập
   validation bên trong mỗi lượt. Giữ CAL040 và CAL041 trùng dữ liệu cùng nhóm.
3. Chọn Spatial8k bằng dữ liệu phát triển, huấn luyện lại 4 epoch với seed 42.
   Tệp float32 có 88,384 byte. Nén zlib còn 79,287 byte.
   Giải nén khôi phục từng byte và chip kiểm tra SHA-256 khi khởi động.
4. Biên dịch cho ESP32-S3 240 MHz, flash 16 MiB, OPI PSRAM 8 MiB. Dùng ESP-DSP
   cho FFT. Trọng số và phép suy luận giữ float32.
5. Nạp firmware qua COM5. Sau mỗi lần trong 3 lần reset độc lập, phát lại 54 bản ghi
   với 156 sự kiện. Mọi nhãn sự kiện khớp PC. Sai lệch tuyệt đối lớn nhất
   là 9.4031e-06 cho điểm dự đoán và 0.00056076 cho đặc trưng.
6. Trên Windows/WSL, 33 kiểm thử pytest đạt. Đối chiếu C++ trên 327 bản ghi
   phát triển với 948 sự kiện. Trên chip, kiểm tra CRC, NaN, im lặng, tràn hàng đợi,
   nhầm mã trái, hủy và reset giữa phiên. Mô phỏng lỗi hash, giải nén và cấp phát
   bộ nhớ để kiểm tra hành vi từ chối trả nhãn.

## So với mô hình gốc

| Mô hình | Dung lượng trước nén | Đúng theo trái | Macro F1 |
|---|---:|---:|---:|
| Baseline float32 | 90.428 byte | 14/18 | 0,6822 |
| Spatial8k float32 | 88.384 byte | 14/18 | 0,6822 |

Spatial8k có 21.171 tham số và đầu vào log-mel 40 × 20. Kiến trúc và cách xử lý
âm thanh đã thay đổi so với baseline. Nén zlib chỉ thay đổi cách lưu Spatial8k.
Tập 18 trái đã được dùng trong các nghiên cứu trước. Khoảng tin cậy Wilson 95%
cho 14/18 là 54,8–91,0%, cho 2/5 là 11,8–76,9%.

Trên dữ liệu phát triển, macro F1 trung bình là 0.7684 khi sạch
và 0.7216 khi thêm nhiễu ESC-50 ở 15 dB sau khi cắt sự kiện.
Thử nghiệm này chưa đánh giá khả năng tìm thời điểm gõ trong phòng có nhiễu.

## Firmware và bộ nhớ

Ứng dụng chiếm 726,864 byte trong mỗi vùng OTA 4 MiB khi cài đặt.
SHA-256 của ứng dụng là `295fe7d921f7c8f2a6fe81d3aa8ba2167633386c032aa50decfffcf88a629a3e`.
Bản đo chứa cả mô hình thô lẫn bản nén để thử sáu cách đặt bộ nhớ.
Mặc định trọng số và vùng nhớ làm việc đều ở PSRAM để dành RAM nội cho DMA và USB.

| Trọng số | Vùng nhớ làm việc | Số lần suy luận | Trung vị (µs) | p95 (µs) |
|---|---|---:|---:|---:|
|flash|internal|90|128133.0|128253|
|flash|PSRAM|90|131252.0|131338|
|PSRAM|internal|90|126767.5|126837|
|PSRAM|PSRAM|90|129491.5|129553|
|internal|internal|90|125701.5|125728|
|internal|PSRAM|90|127618.0|127658|

## Thời gian xử lý các cửa sổ đã lưu

| Cửa sổ | DSP (µs) | Suy luận (µs) | Tổng tính toán (µs) |
|---|---:|---:|---:|
|5|24302|646340|671517|
|7|33904|904870|939914|

Đây là trung vị từ dữ liệu phát lại. Thời gian chờ người gõ nằm ngoài phép đo.
Mỗi phiên kiểm tra chức năng dùng 3 bản ghi khác nhau của cùng một trái.
Chế độ mặc định lưu tối đa 7 cửa sổ trong 22.400 byte PSRAM. Sau 5 lần gõ,
nếu thiếu đồng thuận có thể thêm 2 lần mà vẫn giữ các điểm đã tính.
Nếu vẫn chưa chắc chắn, trả về lớp −1. Các ngưỡng 0,65 cho điểm, 0,20 cho
chênh lệch và 0,80 cho đồng thuận chưa được hiệu chuẩn với micro này.

## Kế hoạch kiểm chứng trên trái thật

Đường thu micro và đường phân loại bằng dữ liệu phát lại đã được kiểm tra riêng.
Bước tiếp theo là kiểm tra phát hiện từng lần gõ từ bộ đệm với kích thích có
thời điểm đã biết. Sau đó thu 5–7 lần gõ tay mỗi trái, ghi mã trái, phiên, thiết bị,
vị trí gõ và nhãn độc lập. Chia nhóm theo trái trước khi huấn luyện. Chỉ dùng
dữ liệu huấn luyện cho tăng cường và hiệu chuẩn. Chọn mô hình trên validation.
Khóa tập kiểm tra mới và báo cáo riêng tỷ lệ từ chối, macro F1 và kết quả từng lớp.

## Tái lập và bằng chứng

Xem `firmware/esp32s3_resume/I2S_INPUT.md` và `reports/antigravity_resume/`.
Các tệp `hardware_summary.json`, `i2s_signal_analysis.json`, `i2s_recheck_20261215.json`
và `raw_log_manifest.json` ghi chỉ số và mã kiểm tra. Hai tệp WAV giữ riêng trong
Downloads trên Windows và Mac. Phần web và BLE nằm ngoài đợt kiểm tra này.

```sh
cd /home/billy/CoCo
CUDA_VISIBLE_DEVICES='' .venv/bin/python -m pytest -q
.venv/bin/python scripts/audit_i2s_snapshot.py ../CoCo-training-cache/mic-20261215
# Trên Windows, dùng đúng cổng hiện tại và firmware đã nạp để tạo ba bộ kết quả
# python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset1 --reset
# python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset2 --reset --queue-before-reset
# python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset3 --reset
# Tổng hợp lại trên WSL
.venv/bin/python scripts/report_resume_completion.py
```
