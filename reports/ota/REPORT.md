# CoCo ESP32-S3 · Cập nhật bằng Safari · 15/12/2026

Bản **2026121502** đã khởi động trên board CoCo-78C8 ở app1, pending=0.
Ứng dụng 1.419.680 byte, còn 2.774.624 byte trong phân vùng 4 MiB.
Gói OTA có chữ ký dài 1.419.808 byte, SHA-256
`a3e484504a4a5431e8272493092c91dd20db9e34acbd01ea052ccaf53a3e798d`.
Xem `artifacts/ota/manifest.json` để đối chiếu hai mô hình và phần ứng dụng.

## Thao tác trên điện thoại

1. Tải gói CoCo-S3-*.ota.bin **mới hơn** về Tệp trên iPhone, bảo đảm có bản cục bộ. Máy từ chối cùng phiên bản và bản cũ. Gói 2026121502 ở Downloads là bản đã cài.
2. Cấp nguồn ổn định, chờ máy khởi động xong và kết thúc phiên đo. Giữ BOOT 3 giây rồi thả. Nếu giữ khi cấp nguồn, máy có thể vào chế độ nạp USB. Khi cập nhật, máy tạm dừng đo và xử lý micro.
3. Vào Cài đặt Wi-Fi, chọn CoCo-78C8 và dùng mật khẩu riêng của máy đo. Giữ kết nối khi iOS báo mạng không có Internet. Mật khẩu nằm trong tệp riêng trên Mac, không đi kèm gói bàn giao.
4. Mở trực tiếp [trang của máy đo](http://192.168.4.1/) bằng Safari, kiểm tra tên và bản hiện tại, chọn gói đã ký, bấm Cập nhật. Không tắt nguồn. Trang này chạy cục bộ trên ESP32, không cần Bluetooth, Internet hoặc máy chủ riêng.
5. Khi hiện “Đã ghi gói”, đợi ít nhất 15 giây. Vào lại chế độ cập nhật, kết nối lại và tải lại trang để xác nhận số phiên bản. Nếu bị ngắt mạng, kiểm tra bản đang chạy trước khi thử lại. Giữ BOOT 3 giây rồi thả khi không ghi để về chế độ đo. Máy cũng tự thoát sau khoảng 10 phút chờ.

USB 115200 hỗ trợ `OTA INFO`, `OTA START` và `OTA STOP`. Khi đang cập nhật có thể dùng `OTA KEY` ở terminal riêng để lấy lại mật khẩu. Tránh lưu đầu ra vào log.
Bản web đi kèm có mục Máy & Hỗ trợ dẫn tới trang của ESP32. Git giữ bản vá cho web có sẵn, ZIP chứa mã nguồn web và thư mục dist. Chưa triển khai web ra Internet.

## Bằng chứng và giới hạn

- Trước lần OTA đầu, dùng USB đưa firmware thử 2026121501 có cầu chuyển HTTP vào app0. Giữ bảng phân vùng, bootloader và dữ liệu cũ. NVS có thêm mật khẩu AP. Bản sản xuất trong app1 đã bỏ cầu chuyển thử nghiệm. Lần cập nhật tiếp theo sẽ ghi đè app0.
- Máy thật từ chối phiên sai (403), kích thước sai (413), chữ ký sai và nội dung bị sửa (400). Với bản thử cố tình làm hỏng tự kiểm tra, log có OTA HEALTH_FAILED rồi quay về app0, pending=0, ready=1.
- Safari macOS tải trang do ESP32 phục vụ qua bộ chuyển HTTP trên USB. Trình thử tự chọn tệp và nhấn nút. Chip nhận đủ 1.419.808 byte, trả HTTP 200 STAGED. Sau reboot, app1 đã xác nhận, hai lõi hoàn thành một lượt, I2S hoạt động. esptool so khớp ứng dụng tại 0x410000. Kiểm tra lại sau reset và vào/thoát AP thành công. Lần tải này hết thời gian chờ ghi nhận trạng thái giao diện cuối. Lần kiểm tra riêng trên Safari 27.0.1 dùng HTML từ binary và phản hồi phát lại cho thấy 100% và “Đã ghi gói”.
- Mac quét thấy CoCo-78C8 kênh 6, RSSI −36 dBm. Chưa kiểm thử toàn bộ đường truyền trực tiếp qua Wi-Fi trên iPhone, thao tác chọn tệp bằng tay hoặc nút BOOT vật lý. Lúc thử dùng lệnh USB để vào chế độ cập nhật.
- Ba lần reset, 30 đầu vào chạy từng mô hình tuần tự và song song. Cả hai Float32 giữ nhãn so với tham chiếu, sai số tuyệt đối tối đa 4,17×10⁻⁷. Trung vị xử lý song song 218,77 ms mỗi cặp. Dùng đặc trưng lưu đệm cho 5 và 7 lần gõ mất 1,10 và 1,54 giây, bổ sung 2 lần mất 0,44 giây. 12 mẫu kiểm tra khớp vị trí và số lần gõ qua bộ lọc, hai phiên nền không có nhãn. Không ghi nhận lỗi đọc hoặc tràn DMA. Đây là kiểm tra hồi quy, chưa đo độ chính xác trên trái thật với micro hiện tại.
- Windows build Arduino-ESP32 3.3.10, TypeScript và Vite thành công. WSL chạy 40 kiểm thử đạt, 18 cảnh báo. Dùng `.venv/bin/python scripts/report_dual_core.py --ota` với cache kiểm thử để đối chiếu. Nhật ký trong ota-logs của ZIP.

## Phát hành tiếp theo

1. Trên WSL, tăng COCO_RELEASE trong `firmware/esp32s3_resume/ota_release.h`, ví dụ 2026121503. Giữ khóa công khai, bảng phân vùng và cơ chế xác nhận sau tự kiểm tra. Loại mọi cờ COCO_USB_TEST và COCO_FAIL_HEALTH_TEST.
2. Đồng bộ sketch vào thư mục build Windows và biên dịch đúng cấu hình của máy. Ví dụ từ gốc repo WSL đã thiết lập Arduino CLI và thư viện như máy build này.

```bash
set -e
B=/mnt/c/Users/Billy/CoCo-resume
cp firmware/esp32s3_resume/*.{h,cpp,ino,csv,ps1} "$B/esp32s3_resume/"
powershell.exe -NoProfile -File 'C:\Users\Billy\CoCo-resume\esp32s3_resume\build-windows.ps1' </dev/null
cmp "$B/build/esp32s3_resume.ino.partitions.bin" artifacts/antigravity_resume/esp32/esp32s3_resume.ino.partitions.bin
/usr/bin/python3 scripts/ota_sign.py --release 2026121503 --app "$B/build/esp32s3_resume.ino.bin" --out /mnt/c/Users/Billy/Downloads/CoCo-S3-2026121503.ota.bin
```

3. Giữ riêng khóa ký P-256 tại `~/.local/share/coco/ota/signing.pem` trên WSL, quyền 600. Cần sao lưu an toàn. Nếu mất khóa, phải khôi phục khóa hoặc nạp lại khóa tin cậy qua USB. Tệp OTA có đầu gói 128 byte, chỉ dùng trên trang của máy đo. Không ghi trực tiếp tệp này bằng esptool.
4. Firmware kiểm tra phiên, chữ ký ECDSA và kích thước trước khi ghi phân vùng dự phòng, đối chiếu SHA-256 và kiểm tra ảnh ứng dụng trước khi chuyển boot. Lần khởi động đầu chỉ xác nhận khi hai mô hình suy luận được và DMA nhận mẫu không lỗi. Không bật Secure Boot hay thay đổi eFuse. Bảo vệ chữ ký áp dụng cho đường cập nhật web. Chỉ dùng Wi-Fi riêng của máy đo.
