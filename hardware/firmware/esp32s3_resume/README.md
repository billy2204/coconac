# CoCoNac 0.1.1 · 2026121807

Firmware ESP32-S3 cho thiết bị 16 MiB flash, 8 MiB OPI PSRAM. Bản 1806 lưu tại commit 69bc0bd. Bản 1807 dùng cùng mô hình Spatial8k và DS8k, chỉ thay đổi cách báo kết quả qua BLE. Thiết bị phân loại tại chỗ. BLE truyền trạng thái, kết quả và gói OTA. Wi-Fi tắt.

## Xem trên iPhone bằng nRF Connect

1. Tìm **CoCoNac**, chọn Connect rồi mở dịch vụ bắt đầu bằng **93fc2200**. Nếu Mac đang giữ kết nối, ngắt ở Mac trước.
2. Chọn cách đọc văn bản UTF-8. Nhấn Read để xem ngay, bật Notify ở 2201 và 2202 để theo dõi lượt mới.
3. Gõ trên cùng một trái. Chờ đến khi có kết quả hoặc yêu cầu gõ lại trước khi đổi trái. Sau mỗi lượt máy nghỉ 3 giây.

Các UUID bên dưới có đuôi chung `-77c9-4ed8-929b-0043434e4143`.

| Tiền tố | Cách đọc | Ý nghĩa |
|---|---|---|
| 93fc2201 | Read, Notify | Trạng thái hiện tại. Ví dụ `#1 3/5`, `#1 5/7`, `#1 DUA NON` hoặc `#1 GO LAI`. |
| 93fc2202 | Read, Notify | Kết quả đã chốt gần nhất, gồm ID và DUA NON, DUA VUA hoặc DUA GIA. Giữ qua ngắt kết nối. |
| 93fc2203 | Read | Phiên bản và số build. |
| 93fc2204 | Read, Notify | Điện áp và phần trăm pin mỗi 5 giây. PIN N/A khi ADC chưa cho số đo hợp lệ. |

ID bắt đầu từ 1 và chỉ tăng sau khi chốt nhãn. Sau 10 giây không có cú tiếp theo, tiến độ hết hạn. Khi thử lại hoặc hết hạn, 2202 vẫn giữ kết quả đã chốt trước đó. Khởi động lại xóa trạng thái và ID trong RAM.

Device Information (180A) cung cấp hãng, model và phiên bản. Battery Level (2A19) có giá trị khi đo được pin. Kênh nhị phân `beb5483e-36e1-4688-b7f5-ea07361b26a8` giữ định dạng v1 19 byte. Từ bản 1807, kênh này gửi **một gói cho mỗi kết quả đã chốt**. Ba điểm số là trung bình theo phiên, thời gian tính là của cú cuối. Kênh telemetry đuôi 26a9 dùng 8 byte và cập nhật mỗi 5 giây. Đọc 2201 nếu cần theo dõi số cú.

## Mac

Từ thư mục `hardware/`, dùng Python 3 có bleak và cryptography. Nếu Mac đã cài trình cập nhật thì lệnh theo dõi tự đọc định danh từ LaunchAgent.

```sh
python3 scripts/ble_monitor.py
python3 scripts/ble_monitor.py --mac "$BOARD_MAC" --peripheral "$PERIPHERAL"
```

Nhấn Ctrl+C để giải phóng kết nối trước khi OTA. Bản 1806 nhận OTA qua dịch vụ 93fc2100. Dùng đúng địa chỉ của board và UUID CoreBluetooth đã xác nhận. Trình gửi kiểm tra chữ ký, thiết bị đích, phiên bản và trạng thái sau khi khởi động.

```sh
python3 scripts/ble_update.py --mac "$BOARD_MAC" --peripheral "$PERIPHERAL" --file "$SIGNED_PACKAGE"
```

Trình cập nhật tự động trên Mac dùng thư mục `~/Library/Application Support/CoCoNac/BLE-OTA/Inbox`. Chỉ đặt gói đã ký hoàn chỉnh có đuôi .ota.bin vào đó. Có thể dùng scripts/install_ble_update_mac.py với hai tham số định danh ở trên để cài. Giữ thiết bị có nguồn và ngừng gõ khi đang OTA.

## Build

Arduino-ESP32 3.3.11, NimBLE-Arduino 2.5.1, Adafruit GFX 1.12.6, SSD1306 2.5.17 và BusIO 1.17.4. INMP441 dùng BCLK 42, WS 40, DIN 41. OLED dùng SDA 8, SCL 9. ADC pin dùng GPIO 3.

```sh
python3 -m pytest -q tests/test_auto_tap_gate.py tests/test_ble_update.py tests/test_ota_sign.py
PYTHON=python3 scripts/build_ble_ota.sh /tmp/coconac-release
```

Tăng COCO_RELEASE trong ota_release.h cho bản mới. Khóa P-256 tại ~/.local/share/coco/ota/signing.pem phải khớp ota_public.h. Giữ khóa riêng và gói build ngoài Git.

Chỉ gửi gói ứng dụng .ota.bin đã ký. Thiết bị hiện dùng hai slot 3 MiB. Bảng partitions.csv đi kèm dùng cấu hình 4 MiB khác với board đang chạy, không nạp bảng đó, bootloader hoặc ảnh merged. Trình nhận kiểm chữ ký, SHA-256 và kích thước trước khi ghi vào slot còn lại. Lần khởi động tiếp theo kiểm tra I2S, hai mạng FP32, bộ đếm tự động và BLE trước khi xác nhận.
