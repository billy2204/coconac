# CoCoNac 0.1.1 · Tình trạng ngày 17/12/2026

**Board vẫn thu cục bộ. Bản BLE 2026121706 đã build và ký trên Mac, chưa nạp được lên board.** Chưa nhận được đoạn âm thanh mới nào qua BLE trong phiên này.

| Thành phần | Kết quả |
| --- | --- |
| Board ESP32-S3 | Bản 2026121703 đã trả về `OTA STAGED 2026121704`. Người dùng thấy `MIC REC`, phù hợp với bản thu cục bộ. Chưa đọc được số bản và phân vùng sau khi khởi động lại. |
| Thử vào OTA | Sau khi giữ BOOT và thả, bộ đếm về 00 rồi tăng lại. Mac không thấy `CoCo-78C8` qua nhiều lượt quét. Chưa xác định nguyên nhân. Đã dừng quét và dừng dịch vụ nghe qua mạng trên Mac. |
| Bản 2026121705 | Bản thử truyền qua Wi-Fi chưa nạp, đã loại khỏi phương án triển khai. |
| Bản 2026121706 | Firmware ứng viên chỉ gửi âm thanh qua Bluetooth LE. Wi-Fi chỉ dành cho cập nhật firmware có chữ ký khi chủ động vào OTA. Không chạy phân loại trong chế độ thu. |
| Kiểm thử | 42 kiểm thử dự án đạt, 18 cảnh báo thư viện. Hai kiểm thử riêng của bộ nhận BLE đạt. Mô phỏng chạy mã gửi C++ với BLE giả lập đã khớp đủ 3 × 160.000 mẫu. Chưa đo tốc độ, độ ổn định hoặc chất lượng âm trên board với bản này. |

## Chu kỳ thu và gửi dự kiến

1. Thu 10 giây khi cả hai radio tắt. INMP441 dùng I2S Philips, kênh trái, 16 kHz, slot 32-bit. BCLK nối GPIO42, WS nối GPIO40, SD nối GPIO41.
2. Chốt 160.000 mẫu PCM 24-bit vào PSRAM. Bỏ đoạn nếu có lỗi đọc hoặc tràn DMA trong cửa sổ thu.
3. Bật BLE, xác thực Mac và gửi dữ liệu mã hóa. Mac kiểm tra tính toàn vẹn, yêu cầu gửi lại từ vị trí thiếu nếu cần và lưu WAV gốc trước khi xác nhận.
4. Tắt BLE, chờ 0,5 giây rồi bắt đầu đoạn kế tiếp nếu Mac yêu cầu. Có khoảng nghỉ giữa các đoạn. Mặc định nhận ba đoạn. Khi mất kết nối, bản ghi chờ gửi lại ở RAM và sẽ mất nếu khởi động lại.

## Phân tích tín hiệu trước đây

So sánh giây 1 đến 11 từ hai bản thu cũ cùng câu phát thử qua loa Mac. Mức 150–3.500 Hz giảm từ −59,82 xuống −81,36 dBFS khi tắt sóng. Tự tương quan ở độ trễ 1.639 mẫu giảm từ 0,3425 xuống −0,0006. Tuy vậy, 99,951% năng lượng phổ ước lượng ở bản tắt sóng vẫn nằm dưới 80 Hz. Kết quả cho thấy một phần nhiễu lặp có liên quan đến chế độ truyền. Chưa tách được ảnh hưởng của nguồn, module mic và môi trường. Chưa có bằng chứng lời nói rõ hơn hoặc độ chính xác phân loại tăng.

Xem [phép đo trước đây](../voice_20261217/REPORT.md) và [hướng dẫn BLE](../../firmware/esp32s3_resume/I2S_INPUT.md). Các hướng dẫn WebSocket cũ chỉ dùng để đối chiếu lịch sử.

## Việc cần xác minh trên thiết bị

- Kiểm tra tại sao board quay lại `MIC REC` sau khi thả BOOT. Xác nhận đúng thiết bị và trạng thái OTA trước khi cập nhật. Chỉ nạp bản đã ký qua OTA.
- Chạy [bộ nhận trên Mac](../../scripts/mic_batch.py) với `--count 3` và khóa riêng khớp với firmware. Xác minh trường `release` bằng 2026121706 trong bản ghi BLE đã xác thực, số mẫu từng đoạn, bộ đếm lỗi và thời gian truyền.
- So sánh dữ liệu WAV gốc trên cùng điều kiện âm học. Bản `listen` được lọc và tăng mức riêng, chỉ dùng để nghe thử.

Mã nguồn dùng Arduino-ESP32 3.3.11, NimBLE-Arduino 2.5.1, CPU 240 MHz, flash 16 MiB và OPI PSRAM 8 MiB. Hai phân vùng ứng dụng trên board có dung lượng 3 MiB mỗi phân vùng. Gói OTA đã ký trên Mac dài 1.219.120 byte, SHA-256 `f2f9ab50995cad2d7599d0da491263bc1f428098a8c6424ad7df40acff68b58d`. Gói chứa cấu hình riêng của thiết bị. Khóa, gói OTA, bản ghi và tiện ích triển khai riêng trên Mac được giữ ngoài Git.
