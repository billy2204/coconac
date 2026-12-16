# CoCoNac với nRF Connect và micro qua Wi-Fi

Firmware **0.1.1** cho ESP32-S3, flash 16 MiB, OPI PSRAM 8 MiB, CPU 240 MHz.
Mã OTA tăng dần là 2026121702. Build trên macOS với NimBLE-Arduino 2.5.1 và Arduino-ESP32 3.3.11.

## Kiểm tra bằng nRF Connect

1. Mở Scanner, tìm `CoCoNac`. Xem tên trong gói quảng bá nếu iOS còn giữ tên cũ.
2. Chọn Connect rồi Discover services. Nếu điện thoại còn nhớ dịch vụ cũ, làm mới danh sách dịch vụ và kết nối lại.
3. Nhấn Read ở từng mục. Chọn UTF-8 cho trường văn bản. Có thể bật Notify cho hai mục pin.

| Dịch vụ | Mã | Dữ liệu |
| --- | --- | --- |
| Device Information 180A | 2A29, 2A24 | CoCoNac, CoCoNac |
| Device Information 180A | 2A27, 2A26 | ESP32-S3, 0.1.1 |
| Device Information 180A | 2A28 | Spatial8k + Legacy FP32 |
| Battery Service 180F | 2A19 | Phần trăm, số nguyên 8 bit, đọc và thông báo khi thay đổi |
| Battery Service 180F | 2BED | Trạng thái pin. Byte thứ hai có bit 0 bằng 1 khi phép đo hợp lệ |
| CoCo acf01700 | acf01701 | Điện áp cả bộ pin theo mV hoặc No valid battery reading |
| CoCo acf01700 | acf01702 | Trạng thái Wi-Fi, địa chỉ IP và cổng |
| CoCo acf01700 | acf01703 | Kết quả tự kiểm tra model và I2S khi khởi động |

Trong [Nordic UART Service](https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v15.2.0/page/ble_sdk_app_nus_eval.html), bật Notify trên TX `6E400003`. Ghi một lệnh UTF-8 vào RX `6E400002` và đọc phản hồi dạng UTF-8. UUID dịch vụ bắt đầu bằng `6E400001`, cả ba có hậu tố `-B5A3-F393-E0A9-E50E24DCCA9E`. Giao thức chỉ trả lời các truy vấn sau.

| Lệnh | Kết quả |
| --- | --- |
| INFO | CoCoNac 0.1.1 |
| VER | 0.1.1 |
| BAT | Điện áp đã hiệu chỉnh và phần trăm ước tính. HIGH khi vượt 8,40 V |
| RAW | Điện áp bộ pin tính theo tỉ số chia danh định trước hiệu chỉnh |
| ADC | Điện áp ở GPIO 3 và độ trải của nhóm mẫu giữa, đơn vị mV |

Các UUID riêng của CoCo dùng cùng hậu tố `-c074-4dcc-99f9-47ad98ad1852`. nRF Connect có thể hiển thị chúng là Unknown Service. Đọc descriptor 2901 để xem tên. Những thông tin trên cho phép đọc ở gần mà không cần ghép đôi. BLE không mang âm thanh, mật khẩu, lệnh điều khiển hoặc lệnh nạp.

## Hiệu chỉnh pin riêng cho board 78C8

Ngày 16/12/2026, firmware 2026121604 báo 10 giá trị từ 8,589 đến 8,615 V, trung bình 8,6058 V. Người dùng đo được 8,21 V khi đầy. Chỉ chip có eFuse `c878e48fcba4` dùng hệ số 82100/86058. Các board khác giữ hệ số 1 và mốc đầy 8,40 V.

GPIO 3 dùng cầu chia danh định 220 kΩ/100 kΩ. Mỗi 5 giây lấy 32 mẫu, giữ 16 mẫu giữa rồi nhân 3,2 và áp hệ số riêng của board. Độ trải nhóm giữa trên 80 mV, ADC gần bão hòa hoặc tín hiệu quá thấp sẽ trả về trạng thái không có số đo hợp lệ. Xem trường 2BED khi mức pin là 0%. Phần trăm nội suy từ 6,40 đến 8,21 V cho board này. Số đo điện áp vẫn có thể vượt mốc đầy. Hiệu chỉnh một điểm chưa kiểm chứng độ chính xác ở mức pin khác. Đây là chỉ báo hiển thị, không điều khiển mạch sạc. Xem [Bluetooth SIG Battery Service](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/BAS_v1.1/out/en/index-en.html).

## Nạp và nghe

- Giữ nguyên phân vùng thật của board. Gói `.ota.bin` có chữ ký chỉ dành cho giao diện cập nhật CoCo trên Safari. Không dùng gói có header này với công cụ nạp app thô. Không nạp lại bảng phân vùng từ bản build. Kiểm tra dung lượng phân vùng đích bằng /status. Bản build này giữ giới hạn app 2 MiB.
- Khi build, dùng `python scripts/generate_monitor_keys.py PRIVATE_DIR` trong thư mục riêng. Giữ lại cùng `monitor.json` của thiết bị qua các bản cập nhật. Chép `monitor_keys.h` sang thư mục sketch dùng để build. Giữ kín cả hai file và ảnh firmware vì chứa khóa truy cập micro.
- Dùng khóa P-256 đã được board tin cậy ở `~/.local/share/coco/ota/signing.pem` với quyền 600. Từ thư mục dự án trên Mac chạy `python scripts/ota_sign.py --release 2026121702 --app PATH_TO_APP --out CoCo-S3-2026121702.ota.bin`. Khi Mac đang kết nối mạng thiết lập của board, dùng Safari mở `http://192.168.4.1:8788/` để gửi gói đã ký.
- Trên Mac cài `aiohttp` và `cryptography`. Chạy `python scripts/monitor_local.py --key PRIVATE_DIR/monitor.json`. Bridge nhớ IP do đúng board đã xác thực cung cấp và thử IP đó trước mDNS. Nếu địa chỉ đổi và mDNS không phân giải được, thêm `--host IP_CUA_BOARD`. Dùng `--check` để yêu cầu 125 gói. Mở [trang nghe trên Mac](http://localhost:8792/) rồi bấm **Nghe trực tiếp**. Chọn bản thu nếu chỉ muốn nghe lại file WAV.
- INMP441 ở 16 kHz, kênh trái, slot 32 bit, GPIO 42/40/41. Mỗi gói WebSocket chứa 1600 mẫu PCM24 trong int32. Tải PCM danh nghĩa là 64.000 byte/s trước khi cộng header và xác thực. Máy chủ chỉ lắng nghe 127.0.0.1. Luồng trực tiếp không ghi file.
- `python tests/check_monitor_loopback.py` chạy với board mô phỏng, cần hai cổng localhost 8788 và 8792 trống. Bài này không đo chất lượng thu thực tế.

Đã kiểm tra build trên Mac và phát lại số đo từ 1604 qua hàm hiệu chỉnh. Cần kiểm tra lại bằng nRF Connect trên iOS và đồng hồ sau khi nạp 0.1.1.

Xem [đo trên thiết bị và hạn chế của micro](../../reports/device_audio_20261216/REPORT.md).

Xem [kiểm chứng tín hiệu và bộ lọc mới](../../reports/device_audio_20261217/REPORT.md).
