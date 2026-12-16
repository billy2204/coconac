Cập nhật kết quả ngày 17/12 ở [báo cáo mới](../device_audio_20261217/REPORT.md). Phân tích theo thời gian đã xác nhận mic có đáp ứng âm thật. Các nhận định bên dưới là lịch sử của lượt kiểm tra ban đầu.

# CoCoNac 0.1.1 trên Mac và ESP32-S3, ngày 16/12/2026

Chưa nghiệm thu micro như một đầu vào âm thanh hợp lệ. Board nhận dữ liệu I2S nhưng chưa tái hiện âm thử phát từ loa Mac. Phần model và đường truyền đã có kiểm chứng riêng. Giữ mục tiêu kiểm tra toàn hệ thống ở trạng thái đang làm.

## Đường xử lý đã kiểm tra

INMP441 → I2S Philips master RX trái, 16 kHz, slot 32 bit, GPIO BCLK42/WS40/DOUT41 → DMA CPU0 → vòng đệm PCM24 30 giây trong PSRAM. Trên CPU1, tìm tiếng gõ và loại tín hiệu lỗi trước khi tính log-mel 40×20. Các cửa sổ đạt yêu cầu được lưu riêng, tối đa 7. Spatial8k chạy CPU1, Legacy chạy worker CPU0. Giữ nguyên trọng số float32 của cả hai. Điều kiện trả nhãn vẫn yêu cầu ít nhất 5 lần gõ và các kiểm tra đồng thuận.

Trọng số khôi phục từ zlib và kiểm SHA256. Arena Spatial 96 KiB, Legacy 64 KiB hiện ở PSRAM. Mục đích là dành RAM nội cho DMA, hai radio và HTTP. Khi có Wi-Fi và BLE, heap nội còn khoảng 66 KiB thay cho khoảng 16 KiB trước thay đổi.

Chỉ phiên WebSocket đã chứng minh có khóa micro mới dùng được các lệnh chẩn đoán. Chúng chuyển yêu cầu về CPU1 bằng biến atomic để tránh hai task cùng sửa interpreter hoặc phiên gõ. Lệnh T đưa 800 số float32 vào hai model để đối chiếu. B/M/E/C bắt đầu, thêm, kết thúc hoặc hủy phiên gõ. L/R/S là các thử nghiệm kênh trái, phải và hoán đổi hai chân clock. Sau kiểm tra luôn trở lại L. Nordic UART chỉ đọc thông tin, không nạp model hay điều khiển các phép thử này.

Chi tiết ESP-IDF thay đổi được đối chiếu với [mã nguồn httpd_uri.c v5.5.5](https://github.com/espressif/esp-idf/blob/v5.5.5/components/esp_http_server/src/httpd_uri.c). Trên bản này, upgrade thành công trả về trước khi gọi URI handler, nên không thể dựa vào callback GET cũ để cấp phát session.

## Các sửa lỗi đã nạp

- ESP-IDF 5.5.5 bỏ qua URI handler khi nâng cấp WebSocket. Phiên xác thực nay tạo khi nhận gói hello đầu tiên.
- TCP_NODELAY và gói 1600 mẫu, tương đương 100 ms, thay cho 640 mẫu/40 ms. Tránh giới hạn tốc độ do chu kỳ hỏi–đáp.
- Đệm cho phép bên nghe chậm tối đa 3 giây trước khi quay về đầu luồng đang chạy. Vòng PCM vẫn giữ 30 giây.
- Khóa ký P-256 gốc đã sao chép qua SSH từ WSL vào Mac theo cho phép của người dùng. Đối chiếu khóa công khai trước khi lưu ở ~/.local/share/coco/ota/signing.pem với quyền 600. Khóa và firmware chứa khóa micro nằm ngoài Git.

Phiên bản hiển thị là 0.1.1. Mã cập nhật nội bộ tăng dần. Tên quảng bá, tên model đều CoCoNac. Model AI vẫn là Spatial8k + Legacy FP32.

Bản cuối đã nạp và kiểm lại là **0.1.1 / build2026121613**. Ảnh app 1.711.280 byte, gói OTA có chữ ký 1.711.408 byte. Phân vùng OTA đích trên board thật là 3 MiB. Giới hạn build dùng 2 MiB.

Sửa lỗi sau kiểm tra là lưu kết quả cuối trước khi xóa phiên và xóa kết quả OLED cũ bằng màn hình GÕ LẠI sẵn có khi bắt đầu hoặc khi lượt gõ bị lỗi. Kết luận hợp lệ vẫn giữ trên OLED cho đến lượt tiếp theo. Các bài native đã kiểm tra lớp và số lần gõ sau khi phiên kết thúc.

## Đo trên board thật

| Kiểm tra | Kết quả | Giới hạn |
| --- | --- | --- |
| Hai model, 6 vector lưu sẵn và vector 0 | 7/7 cùng nhãn với TensorFlow Lite PC | Chỉ kiểm tính tương đương triển khai |
| Sai số điểm lớn nhất Spatial8k | 3,58e-7 | Tập vector nhỏ |
| Sai số điểm lớn nhất Legacy | 1,79e-7 | Tập vector nhỏ |
| Thời gian cặp model | Khoảng 234–238 ms với Wi-Fi và BLE bật | Chưa bao gồm DSP và chờ gõ |
| NaN đầu vào | Từ chối, sau đó vector hợp lệ chạy đúng | Chẩn đoán riêng |
| Thu nền 5 giây | 5 cửa sổ qua lọc, lớp -1, chưa đồng thuận | Một phép thử âm ngoài trái cây |
| 5 phiên × 60 giây ở build1608 | 0 lỗi đọc, 0 tràn DMA, heap ổn định sau phiên đầu | 2 lần bỏ mẫu khi chạy 7 suy luận dồn |
| 3 phiên × 60 giây ở build1609 | 0 lần bỏ mẫu, 0 lỗi đọc, 0 tràn DMA | Có suy luận dồn và kiểm nối lại |
| 2 phiên × 60 giây trên bản cuối1613 | 0 bỏ mẫu, 0 lỗi đọc, 0 tràn DMA; 7 vector vẫn khớp PC | Thử lại sau khi thêm telemetry và clock diagnostics |
| Bằng chứng xác thực sai | Đóng phiên, HTTP vẫn hoạt động | Kiểm tra một tình huống |
| Tên quảng bá + DIS + NUS | CoCoNac, CoCoNac, 0.1.1; trả lời VER/BAT/INFO/RAW/ADC | CoreBluetooth trên Mac, chưa trực tiếp iPhone |
| Điện áp sau hiệu chỉnh | Khoảng 8,182–8,183 V, 98–99% | Lần đọc sau nạp, hiệu chỉnh một điểm |

Không suy ra chạy không lỗi vô thời hạn từ các lượt đo trên. Chưa có nghiệm thu quả thật hoặc phép đo pin tại nhiều mức.

## Micro và đối chiếu loa/mic Mac

Loa phát là MacBook Air Speakers, mặc định hệ thống. Micro đối chiếu là MacBook Air Microphone. Không dùng nguồn Teams hoặc điện thoại.

Thử 440 Hz, 1 kHz và 2,2 kHz. Trong các cửa sổ một giây, phần năng lượng tương ứng quanh từng âm chiếm tối đa khoảng 85%, 92%, 80% trên micro Mac. Trên ESP32, tương ứng chỉ khoảng 0,53%, 0,039%, 0,00061% của năng lượng trên 80 Hz. Khoảng 98% năng lượng ESP32 nằm dưới 80 Hz.

Kênh phải thử cho toàn số 0. Kênh trái có dữ liệu nhưng kết quả phổ không đủ chứng minh đang thu đúng âm ngoài môi trường. Chưa phân biệt được lỗi phần cứng, dây, nguồn hoặc điều kiện đặt micro từ xa. Việc DMA chạy và mẫu khác 0 không chứng minh micro thu tốt. Các WAV và mẫu micro nằm riêng trên Mac ở Documents/CoCo-hardware-tests/ws-20261216/mic-audit. Không đưa chúng vào Git.

Thử hoán đổi BCLK/WS cũng cho toàn số 0. Đã trả kênh trái và sơ đồ BCLK42/WS40/DOUT41 về cấu hình ban đầu. Phép thử phần mềm này chưa thay thế kiểm tra dây và phần cứng thật.

![Đối chiếu dạng sóng và phổ của hai micro](audio_comparison.png)

## Hướng cải thiện model đã đánh giá

Dùng dự đoán ngoài lượt huấn luyện trên 109 trái phát triển, chia nhóm theo trái. Tính trung bình trong từng rãnh rồi từng trái. Mỗi trái có trọng số bằng nhau. Có 7 trái non, 31 trái chín vừa, 71 trái già. Không mở lại tập kiểm tra lịch sử để chọn phương án này.

| Phương án | F1 macro sạch | F1 macro nhiễu15dB | Trái nhận nhãn / sai khi nhiễu |
| --- | --- | --- | --- |
| Spatial8k | 0,755 | 0,709 | 58 / 7 |
| Spatial5k5 | 0,713 | 0,761 | 68 / 4 |
| Trung bình hai Spatial | 0,703 | 0,759 | 63 / 5 |
| Hybrid8k | 0,643 | 0,618 | 47 / 9 |
| DS8k | 0,692 | 0,724 | 61 / 10 |

Ngưỡng cho bảng là điểm cao nhất ≥0,65 và cách điểm thứ hai ≥0,20. Đây là phép tổng hợp toàn bộ sự kiện của từng trái, không thay thế bài mô phỏng phiên 5–7 lần gõ hoặc bộ kiểm Legacy trên firmware. Không dùng bảng này như độ chính xác trên micro ESP32.

Spatial5k5 là ứng viên cho nhiễu, nhưng mất F1 ở dữ liệu sạch. Chưa có lý do thay Spatial8k trên board. Trộn hai model cũng chưa thắng cả hai điều kiện. Hướng đáng làm tiếp là huấn luyện với đáp ứng micro thật và nhiễu đo được, đồng thời tăng dữ liệu trái non và chín vừa, tách train/validation theo trái và buổi thu. Đóng băng lựa chọn trước khi kiểm trên buổi thu mới.

Đã thử đánh giá quy tắc loại bản ghi có >95% năng lượng dưới 80 Hz. Nó cũng loại 9/327 tệp phát triển có nguồn dừa. Do đó chưa đưa quy tắc này vào firmware. Sẽ cần nhãn sự kiện và mẫu độc lập để phân biệt tiếng gõ thật với lỗi đầu vào. Chỉ đo nhiễu từ board không tạo thêm nhãn độ chín hợp lệ.

Một phương án khác là chỉ cho Spatial8k kết luận khi Spatial5k5 cũng vượt ngưỡng và đồng ý. Trong phép tổng hợp toàn trái này, dữ liệu sạch giảm từ 73 kết luận/4 sai xuống 70/3; nhiễu giảm từ 58/7 xuống 53/4. Nó giảm cả sai và độ bao phủ. Chưa kiểm cùng Legacy hoặc phiên 5–7 gõ trên chip nên chưa triển khai. Có thể kiểm làm model dự phòng ở PSRAM sau khi đầu vào thật được xác nhận. Không diễn giải một phép rà lại dự đoán phát triển thành cải thiện đã được xác nhận độc lập.

Trên build1612 đã đo lại 5 lượt nền, mỗi lượt khoảng 7 giây, sau khi sửa lưu kết quả. Cả 5 đều trả class=-1 với lỗi too_many_taps. Tín hiệu lạ vẫn có thể kích hoạt nhiều đỉnh, nên chưa coi bộ lọc sự kiện đã đủ robust cho thiết bị này. Không ép lấy 7 đỉnh đầu để đưa ra kết luận.

Mac đã trở về Wi-Fi nhà sau các phép đo. ESP32 vẫn phát mạng thiết lập riêng. Nghe trực tiếp qua localhost cần Mac nối cùng mạng với board. Đọc profile Wi-Fi từ Keychain Mac gặp yêu cầu mở khóa và đã dừng sau timeout, chưa đưa mạng nhà vào board. Không diễn giải trang localhost đang chạy là đã có đường nghe trực tiếp qua mạng nhà.

## Việc còn cần xác minh

1. Micro ESP32 có đáp ứng rõ với âm thử sau khi kiểm lại điều kiện đặt mic, nguồn và dây.
2. Một phiên gõ 5–7 lần trên trái có nhãn thật và xác minh kết quả hiển thị.
3. Model cải thiện phải được đánh giá trên trái và buổi thu độc lập từ đúng board.
4. nRF Connect trên iPhone và phép đo pin nhiều mức.

Lỗi chẩn đoán phát hiện sau build1611 là đọc kết quả sau khi phiên đã xóa bộ đệm. Trạng thái Idle cùng class=-1 trong các log cũ không đủ chứng minh model từ chối. Build1612 lưu lại lớp và số sự kiện trước khi xóa, có kiểm thử native cho cả kết luận đã chấp nhận và không chắc chắn. Không dùng các số đọc sau cancel trong log cũ để tuyên bố độ an toàn phân loại.

Các tệp JSON kèm theo chứa bằng chứng và kết quả tính toán. Chưa đánh dấu mục tiêu toàn hệ thống hoàn tất.
