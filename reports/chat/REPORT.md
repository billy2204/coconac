# CoCo-Chat trên ESP32-S3 · 2026121506

## Dùng ngay

- Trong chế độ đo khi máy rảnh, giữ BOOT khoảng 1,5 giây rồi thả để vào chat. Nếu giữ 3 giây từ chế độ đo thì máy vào OTA. Khi đang chat, giữ BOOT 3 giây rồi thả để về đo. Máy tự về đo sau 30 phút không hoạt động. Micro và các mô hình đo dừa tạm dừng khi chat.
- Trên Mac có cáp USB, mở [Safari với câu hỏi mẫu](http://localhost:8791/?v=1506#demo). Bấm **Thành lập năm nào?**. Để thử lại từ đầu, bấm **Cuộc trò chuyện mới**, **Tôi tên là An**, **Tôi tên gì?**. Proxy chỉ chuyển nội dung tới ESP32-S3. Nếu cần mở lại dịch vụ sau khi đăng xuất, chạy `python3 scripts/stories_local.py` trong môi trường có pyserial. Cổng 8791 chỉ lắng nghe trên loopback.
- Qua Wi-Fi, nối CoCo-78C8 bằng mật khẩu riêng của board rồi mở [trang của ESP32](http://192.168.4.1/). Đã thấy mạng phát trên kênh 6. Lượt này kiểm tra Safari trên Mac qua USB, chưa kiểm tra đường truyền vô tuyến từ iPhone.
- Hỏi tối đa 18 từ và 160 byte UTF-8. Trang giới hạn 80 ký tự. Đầu ra tối đa 24 token. Chỉ một phiên có ngữ cảnh tại một thời điểm. Mỗi câu có thể dùng cặp hỏi đáp ngay trước đó. Đổi phiên, tải lại trang hay khởi động lại sẽ mất ngữ cảnh. Khi đổi chủ đề nên bấm **Cuộc trò chuyện mới**. Lịch sử hiển thị trong tab dài hơn phần mô hình nhìn thấy.

## Mô hình và giới hạn

Transformer tự hồi quy tiếng Việt, 1.271.424 tham số, 6 lớp, chiều 128, FFN 352, GQA 8 đầu truy vấn và 4 đầu KV, RoPE, tối đa 96 vị trí. Chip tách từ, tính attention, chọn token có điểm cao nhất rồi truyền từng phần. Mã firmware không tra bảng câu trả lời. Không gọi dịch vụ suy luận ngoài. Trọng số chat dùng 2.542.848 byte FP16 trên flash, mở thành 5.085.696 byte FP32 trên PSRAM. KV cache 294.912 byte. Lượt kế tiếp dùng lại tiền tố khi vị trí trùng khớp, sau khi trượt cửa sổ máy tính lại ngữ cảnh. Đo được 2.978.384 byte PSRAM còn trống sau 9 lượt, nên không dùng swap flash. Bản đo dừa giữ FP32.

Huấn luyện trên GPU Windows WSL với 15.710 chuỗi sinh từ mẫu tự soạn trong `scripts/chat_vi.txt` và `scripts/train_chat_vi.py`. Chỉ có 334 mục từ đầu vào đã chuẩn hóa và 370 mục từ đầu ra. Các chủ đề gồm lời chào, tên quen thuộc, sở thích, thiết bị, gõ dừa và vài thông tin ĐHQG-HCM. Câu mẫu ĐHQG-HCM đã có trong phạm vi huấn luyện. Tham khảo [giới thiệu của ĐHQG-HCM](https://congdoan.vnuhcm.edu.vn/gioi-thieu-ve-dhqg-hcm).

Mô hình có thể ghép sai câu, đoán sai tên hoặc từ chối câu thông thường. Thử riêng trên WSL với tên Sophia cho ra Bình, và câu hỏi về thủ đô Pháp không nhận được đáp án. Xem `host-probes.json`. Khi kiểm thử thêm cần tách mẫu diễn đạt, chủ đề và tên chưa học, chấm riêng từng loại lỗi trên hội thoại thật có sự đồng ý của người dùng.

## Kết quả thiết bị

Bản 2026121506 nạp qua USB vào app1 tại 0x410000 bằng phần ứng dụng tách từ gói đã ký, đối chiếu digest thành công. Ứng dụng 3.994.784 byte còn dư 199.520 byte trong phân vùng 4 MiB. Giữ app0 bản 2026121505. Tự kiểm tra khi khởi động đạt, pending=0, I2S trái 16 kHz hoạt động, hai bộ suy luận báo sẵn sàng và có một lượt chạy. Không đo lại độ chính xác trên trái thật.

Trong 5 phiên, cả 9 câu trả lời từ ESP32-S3 qua HTTP nội bộ và USB khớp từng chữ với bản C++ chạy cùng trọng số trên WSL. Đây là kiểm tra triển khai với các chủ đề đã luyện. Không có điểm chính xác trên tập hội thoại độc lập. Thời gian dưới đây do ESP32-S3 ở 240 MHz đo từ lúc bắt đầu xử lý đến khi phát token, chưa tính toàn bộ độ trễ của trình duyệt. Xem từng lượt trong `esp32.json`.

| Thử nghiệm | Token đầu | Tổng thời gian |
| --- | ---: | ---: |
| Hỏi về ĐHQG-HCM | 1.093 ms | 3.443 ms |
| Hỏi tiếp năm thành lập | 735 ms | 1.958 ms |
| Nhớ tên An | 611 ms | 1.145 ms |
| Phiên mới hỏi tên | 499 ms | 1.538 ms |
| Trung vị 9 lượt | 611 ms | 1.538 ms |

## Khôi phục bản triển khai

Dùng Python trong môi trường WSL của dự án, ở gốc kho mã. Không đưa các tệp sinh tự động vi_weights.cpp hay stories_weights.cpp của 1505 vào thư mục biên dịch 1506. Mã nguồn lịch sử còn tên stories để giữ đường dẫn tích hợp.

```sh
.venv/bin/python scripts/restore_chat.py firmware/esp32s3_resume/chat_weights.cpp
.venv/bin/python -m pytest -q tests
```

Script kiểm SHA-256 của gói OTA và khối trọng số theo `artifacts/ota/chat-1506.json` rồi tạo mã C++ từ chính bản đã triển khai. Để huấn luyện một ứng viên mới trên WSL dùng `scripts/train_chat_vi.py` rồi `scripts/pack_chat.py ../CoCo-training-cache/s3-lm15`. Chỉ lưu checkpoint ngoài Git. Tăng COCO_RELEASE và ký khi phát hành mới. Dùng tệp .ota.bin với giao diện OTA, tuyệt đối không ghi trực tiếp gói có đầu 128 byte vào flash.
