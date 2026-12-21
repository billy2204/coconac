# CoCoNac 0.1.2 · 2026122109

ESP32-S3 N16R8 có 16 MiB flash và 8 MiB OPI PSRAM. Thiết bị phân loại tại chỗ bằng hai mạng FP32 Spatial8k và DS8k như bản 1807. Bluetooth LE truyền trạng thái, kết quả và bản cập nhật. Wi-Fi tắt.

[Cập nhật bằng web](../../../web/README.md) dùng gói OTA đã ký qua Bluetooth. Build 2026122109 tự chuyển ID sau khi chốt kết quả. Ví dụ, OLED hiển thị kết quả của ID 1 cùng ID kế tiếp, rồi hiện ID 2 với 0/5 sau 3 giây. Bluetooth báo `#2 READY` trên 2201 và giữ kết quả của ID 1 trên 2202. Gõ lại hoặc hết thời gian không tăng ID. Máy hoạt động độc lập khi web ngắt kết nối. ID bắt đầu từ 1 sau khi khởi động lại.

## Nạp file ứng dụng trực tiếp từ Mac

Dùng Python 3.11 trở lên với bleak, cryptography và cbor2. Lệnh dưới đây tự đọc định danh của board từ cấu hình CoCoNac trên Mac. Máy chưa cài cấu hình cần thêm `--mac "$BOARD_MAC" --peripheral "$PERIPHERAL"`.

```sh
python3 scripts/ble_bin.py /path/to/esp32s3_resume.ino.bin
```

Chọn duy nhất file ứng dụng từ Arduino, tối đa 3 MiB. Tránh file merged, bootloader và bảng phân vùng. Ngừng gõ, giữ nguồn và ngắt ứng dụng khác đang kết nối. Mac tự tạo chữ ký từ khóa cục bộ cho file được chọn và gửi chữ ký ở trường `auth` của gói đầu. Dữ liệu ảnh bắt đầu ngay từ byte 0 của file `.bin`. Sau khi ghi, Mac đọc lại đúng thiết bị, số build, phân vùng và trạng thái tự kiểm tra.

SMP dùng dịch vụ `8d53dc1d-1db7-4cd3-868b-8a527460aa84` và đặc tính `da2e7828-fbce-4e01-ae9e-261174997c48`. Hỗ trợ SMP v1 nhóm Image, đọc trạng thái và tải ứng dụng. Mỗi yêu cầu tối đa 1.100 byte, có thể chia thành nhiều lần ghi. Chờ ACK trước khi gửi yêu cầu kế tiếp. Phiên có chữ ký có thể tiếp tục trong 30 giây sau khi mất liên kết. Thiết bị tự khởi động lại sau khi xác minh và ghi xong. Không hỗ trợ lệnh reset tùy ý hay ảnh MCUboot.

Nếu dùng trình gửi SMP thông thường không có chữ ký, giữ BOOT 3 giây khi máy đang rảnh, thả khi thấy **BIN 60s**, rồi bắt đầu truyền trong vòng một phút. Chỉ mở khi kiểm soát được các thiết bị ở gần. Trong khoảng này board chấp nhận file CoCoNac từ thiết bị BLE kết nối mà không xác thực nguồn. Mất kết nối sẽ hủy phiên đó. Cả hai cách đều kiểm tra đích ESP32-S3, SHA-256 nội bộ, mã bản phát hành mới hơn và dịch vụ cập nhật trước khi ghi. Bản 1807 cần cập nhật qua đường đã ký trước để có SMP.

## Kiểm tra bằng Nordic UART

Trong nRF Connect, bật Notify ở TX `6e400003` rồi gửi văn bản UTF-8 tới RX `6e400002`. Đọc `6e400004` để xem định danh. Các đặc tính này dùng đuôi `-b5a3-f393-e0a9-e50e24dcca9e`. Có thể dùng khung MicroBlue gồm byte 01, tên lệnh, byte 02, giá trị và byte 03.

- `STATUS` trả về phiên bản, MAC, build, trạng thái mic, tự kiểm tra mô hình, điện áp, mức pin, PWM và OTA. `ADC_HIGH=1` cho biết số đọc vượt 8.400 mV. Đối chiếu bằng đồng hồ trước khi kết luận về điện áp thực.
- `BEEP` thử GPIO 10 ở 2.400 Hz trong 250 ms khi rảnh. Khoảng cách tối thiểu giữa hai lần thử là 3 giây. `PWM OK` xác nhận bộ tạo xung nhận lệnh. Cần nghe trực tiếp để kiểm tra buzzer.
- `LANG:VI`, `LANG:EN` và `LANG:BI` đổi ngôn ngữ OLED.

## Xem trên iPhone bằng nRF Connect

Để đọc nhanh, mở **CoCoNac**, chọn dịch vụ `93fc2200` và nhấn Read ở `93fc2205`. Chuỗi ASCII chứa cả nhãn và giá trị của tên, firmware, MAC gốc, phần cứng và pin. Đọc lại để cập nhật mức pin. Khi ứng dụng hiện hai cột, đọc cột ASCII bên phải. Cột ByteArray bên trái biểu diễn cùng các byte ở hệ thập lục phân.

1. Tìm **CoCoNac**, chọn Connect rồi mở **Device Information** (`180A`). Nếu Mac đang giữ kết nối, ngắt ở Mac trước.
2. Nhấn Read trên **Model Number String** (`2A24`) để xem MAC gốc của ESP32-S3 đọc từ eFuse, dạng `XX:XX:XX:XX:XX:XX`. **Serial Number String** (`2A25`) dùng cùng địa chỉ. Tên Bluetooth vẫn là `CoCoNac`. **Firmware Revision String** (`2A26`) và **Software Revision String** (`2A28`) đều trả về `0.1.2`. Số build dùng riêng cho OTA và lệnh STATUS.
3. Mở **Battery Service** (`180F`) để đọc mức pin tại `2A19`.
4. Mở dịch vụ bắt đầu bằng `93fc2200` để xem kết quả. nRF Connect có thể ghi Unknown Service với UUID riêng. Xem mô tả ở descriptor `2901` bên trong từng đặc tính. Chọn UTF-8 khi đọc các trường văn bản. Bật Notify ở 2201 và 2202 để theo dõi lượt mới.
5. Gõ trên cùng một trái. Chờ đến khi có kết quả hoặc yêu cầu gõ lại trước khi đổi trái. Sau mỗi lượt máy nghỉ 3 giây.

Các UUID bên dưới có đuôi chung `-77c9-4ed8-929b-0043434e4143`.

| Tiền tố | Cách đọc | Ý nghĩa |
|---|---|---|
| 93fc2205 | Read | Tóm tắt thiết bị bằng chữ, gồm tên trường và giá trị. |
| 93fc2201 | Read, Notify | Trạng thái hiện tại. Ví dụ `#1 3/5`, `#1 5/7`, `#1 DUA NON` hoặc `#1 GO LAI`. |
| 93fc2202 | Read, Notify | Kết quả đã chốt gần nhất, gồm ID và DUA NON, DUA VUA hoặc DUA GIA. Giữ qua ngắt kết nối. |
| 93fc2203 | Read | Phiên bản firmware `0.1.2`. |
| 93fc2204 | Read, Notify | Điện áp và phần trăm pin mỗi 5 giây. PIN N/A khi ADC chưa cho số đo hợp lệ. |

ID bắt đầu từ 1 và chỉ tăng sau khi chốt nhãn. Sau 10 giây không có cú tiếp theo, tiến độ hết hạn. Khi thử lại hoặc hết hạn, 2202 vẫn giữ kết quả đã chốt trước đó. Khởi động lại xóa trạng thái và ID trong RAM.

Device Information (180A) cung cấp hãng, model, số sê-ri, phiên bản firmware, phần cứng và phiên bản phần mềm. Battery Level (2A19) có giá trị khi đo được pin. Kênh nhị phân `beb5483e-36e1-4688-b7f5-ea07361b26a8` giữ định dạng v1 19 byte. Từ bản 1807, kênh này gửi **một gói cho mỗi kết quả đã chốt**. Ba điểm số là trung bình theo phiên, thời gian tính là của cú cuối. Kênh telemetry đuôi 26a9 dùng 8 byte và cập nhật mỗi 5 giây. Đọc 2201 nếu cần theo dõi số cú.

## Mac

Từ thư mục gốc repo, dùng Python 3 có bleak và cryptography. Nếu Mac đã cài trình cập nhật thì lệnh theo dõi tự đọc định danh từ LaunchAgent.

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
python3 -m pytest -q tests/test_auto_tap_gate.py tests/test_ble_bin.py tests/test_ble_update.py tests/test_ota_sign.py
PYTHON=python3 scripts/build_ble_ota.sh /tmp/coconac-release
```

Tăng COCO_RELEASE trong ota_release.h cho bản mới. Khóa P-256 tại ~/.local/share/coco/ota/signing.pem phải khớp ota_public.h. Giữ khóa riêng và gói build ngoài Git.

Dịch vụ 93fc2100 chỉ nhận gói .ota.bin đã ký. SMP nhận trực tiếp file .bin. Thiết bị hiện dùng hai slot 3 MiB. Bảng partitions.csv đi kèm dùng cấu hình 4 MiB khác với board đang chạy, không nạp bảng đó, bootloader hoặc ảnh merged. Mac kiểm tra gói và gửi vào slot còn lại. Lần khởi động tiếp theo kiểm tra I2S, hai mạng FP32, bộ đếm tự động và BLE trước khi xác nhận.

## Bản thử nghiệm 2026122109

Lượt có kết quả hợp lệ luôn hiện và gửi `DUA GIA`, dù nhãn model gốc khác. Log `AUTOFRUIT` giữ nhãn model và `AUTOOVERRIDE` ghi nhãn đã hiển thị. Điều này chỉ phục vụ thử giao diện. Có thể yêu cầu `ROLLBACK` qua Bluetooth và bấm BOOT trong 20 giây để quay về phân vùng trước đã xác nhận. Ba lần reset do lỗi trong cửa sổ 30 giây cũng thử quay về bản trước.

Build 2026122109 thay điểm hiển thị 100% bằng mức tin cậy của nhãn model gốc, giới hạn 99%. Điểm này không phải xác suất của dừa già hay độ chính xác của hệ thống.
