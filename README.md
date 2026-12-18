# CoCoNac

CoCoNac phân loại độ chín của trái dừa từ âm thanh gõ vỏ. ESP32-S3 xử lý âm thanh tại chỗ, còn giao diện web nhận dữ liệu qua Bluetooth LE.

| Thư mục | Nội dung | Chạy lệnh từ |
| --- | --- | --- |
| [hardware](hardware/firmware/esp32s3_resume/README.md) | Firmware ESP32-S3 bản 2026121807, hai mô hình FP32, công cụ BLE và kiểm thử | `hardware/` |
| [datasets/coconut27](datasets/coconut27/README.md) | 140 mẫu thật từ 7 trái, mở rộng bằng bootstrap thành 540 mẫu trong 27 nhóm. Còn 7 trái độc lập. | Gốc repository |
| [web](web/README.md) | Giao diện React, kết nối Bluetooth, lịch sử đo và xuất CSV | `web/` |

## Tương thích Bluetooth

Hai phiên bản dùng cùng định dạng nhị phân 19 byte nhưng khác thời điểm gửi dữ liệu.

| Firmware | Mỗi gói nhị phân đại diện cho | Cách xem kết quả |
| --- | --- | --- |
| 1806 | Một cú gõ hợp lệ | Web tổng hợp 5–7 cú gõ cho mỗi trái. |
| 1807 | Một kết quả đã chốt cho cả trái | Xem OLED hoặc dùng dịch vụ BLE `93fc2200`. Trường `93fc2201` báo tiến độ và `93fc2202` giữ kết quả gần nhất. |

**Web hiện dùng cách đếm của 1806.** Với 1807, web có thể tính kết quả của nhiều trái thành một lượt đo. Dùng [hướng dẫn đọc kết quả của 1807](hardware/firmware/esp32s3_resume/README.md) để xem kết luận từ thiết bị.

## Kiểm tra mã nguồn

Chạy mỗi nhóm lệnh từ thư mục gốc của bản sao repo. Kiểm thử phần cứng cần Python 3 với `pytest`, `cryptography` và trình biên dịch C++17.

```sh
cd hardware
python3 -m pytest -q
```

Ứng dụng web dùng Node.js 24 trở lên.

```sh
cd web
npm ci
node --test tests/measurement.test.mjs
npm run build
```

Để chạy web trên máy cá nhân, dùng `npm run serve` trong thư mục `web/` rồi mở `http://localhost:8082`.

Các lệnh cho firmware trong tài liệu thiết bị lấy `hardware/` làm thư mục gốc. Xem lưu ý về phân vùng và chữ ký OTA trước khi cập nhật thiết bị.
