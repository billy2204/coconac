# CoCoNac

CoCoNac phân loại độ chín của trái dừa từ âm thanh gõ vỏ. ESP32-S3 xử lý âm thanh tại chỗ, còn giao diện web nhận dữ liệu qua Bluetooth LE.

| Thư mục | Nội dung | Chạy lệnh từ |
| --- | --- | --- |
| [hardware](hardware/firmware/esp32s3_resume/README.md) | Firmware ESP32-S3 bản 0.1.2 (2026122107), hai mô hình FP32, công cụ BLE và kiểm thử | `hardware/` |
| [training](training/README.md) | Thu và đối chiếu mic Mac và ESP32-S3, xử lý log-Mel, huấn luyện CNN và tinh chỉnh FP32 | `training/` |
| [datasets/coconut27](datasets/coconut27/README.md) | 140 mẫu thật từ 7 trái, mở rộng bằng bootstrap thành 540 mẫu trong 27 nhóm. Còn 7 trái độc lập. | `training/` |
| [web](web/README.md) | Giao diện React, kết nối Bluetooth, lịch sử đo và xuất CSV | `web/` |

## Tương thích Bluetooth

Các bản firmware dùng cùng định dạng nhị phân 19 byte nhưng khác thời điểm gửi dữ liệu.

| Firmware | Mỗi gói nhị phân đại diện cho | Cách xem kết quả |
| --- | --- | --- |
| 1806 | Một cú gõ hợp lệ | Web tổng hợp 5–7 cú gõ cho mỗi trái. |
| Từ 1807 | Một kết quả đã chốt cho cả trái | Xem OLED hoặc dùng dịch vụ BLE `93fc2200`. Trường `93fc2201` báo tiến độ và `93fc2202` giữ kết quả gần nhất. |

Mở [CoCoNac](https://coconac.billyisreal.site) để xem pin, điện áp và phiên bản sau khi kết nối. Web tự kiểm tra [manifest](https://coconac.billyisreal.site/firmware/manifest.json) và đề xuất cập nhật khi số build tăng và phiên bản không thấp hơn hiện tại. [Bản 0.1.2 build 2026122107](https://github.com/billy2204/coconac/releases/tag/v0.1.2-build.2026122107) chuyển ID sau khi chốt kết quả và giữ nguyên ID khi gõ lại.

## Kiểm tra mã nguồn

Chạy mỗi nhóm lệnh từ thư mục gốc của bản sao repo. Kiểm thử phần cứng cần Python 3 với `pytest`, `cryptography` và trình biên dịch C++17.

```sh
cd hardware
python3 -m pytest -q
```

Để [kiểm tra dữ liệu và huấn luyện](training/README.md), dùng Python 3.12 trong môi trường riêng.

```sh
cd training
python3 -m pip install -r requirements.txt
python3 -m pytest -q
```

Ứng dụng web dùng Node.js 24 trở lên.

```sh
cd web
npm ci
node --test tests/*.test.mjs
npm run build
```

Để chạy web trên máy cá nhân, dùng `npm run serve` trong thư mục `web/` rồi mở `http://localhost:8082`.

Các lệnh cho firmware trong tài liệu thiết bị lấy `hardware/` làm thư mục gốc. Xem lưu ý về phân vùng và chữ ký OTA trước khi cập nhật thiết bị.
