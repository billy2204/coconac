# CoCo Chat và kho tài liệu ngoại tuyến · 2026121507

## Sử dụng

Mở [Safari trên Mac](http://localhost:8791/?v=1507#kb) khi chip đang ở chế độ chat. Hoặc nối Wi-Fi CoCo-78C8 và mở [trang trên chip](http://192.168.4.1/). Đã kiểm tra Safari trên Mac qua cầu USB. Chưa thử trực tiếp trên điện thoại. Proxy Python chỉ chuyển tin nhắn. Lệnh chạy lại từ kho mã là `python3 scripts/stories_local.py`, dùng Python có pyserial.

Giữ BOOT khoảng 1,5 giây rồi thả khi máy đo đang rảnh để vào chat. Khi đang chat, giữ 3 giây rồi thả để trở về đo. Chat tự thoát sau 30 phút không dùng. Luồng đo và micro tạm dừng trong lúc chat. BOOT 3 giây ở chế độ đo mở OTA.

Trang tự tìm tài liệu theo chủ đề. Chọn **Chỉ tra tài liệu** để mọi câu đều đi qua tra cứu. Trong chế độ tự động, câu ngoài chủ đề có thể quay về mô hình chat nhỏ. Nên hỏi ngắn, ghi rõ tên trường hoặc mã dự án, tối đa 18 từ và 160 byte UTF-8. Một tab giữ chủ đề gần nhất tại một thời điểm. Bấm **Cuộc trò chuyện mới** khi đổi chủ đề.

- Thử “UIT thành lập năm nào?” rồi “Tiền thân là gì?”.
- Thử “Hội trường VIH có bao nhiêu chỗ?”, “VIH-01” hoặc “Ai là giám đốc ĐHQG HCM?”.
- Phần nguồn hiển thị mã tài liệu và vị trí trong mảng segments của knowledge.json, đếm từ 0. Đối chiếu với bản xuất gốc. Số liệu phản ánh nội dung trong bản xuất và có thể lỗi thời.

## Hoạt động

Bản xuất memer-knowledge-export-v1 được kiểm SHA-256, số lượng bản ghi và nội dung của 152 đoạn so với 7 văn bản gốc. Công cụ chọn câu, đoạn văn và phần tóm tắt của 24 dự án. Công cụ bỏ một số dòng hướng dẫn, email, số điện thoại và dòng POC bằng quy tắc. Kho có thể vẫn chứa tên riêng và dữ liệu nội bộ. Chỉ chia sẻ mật khẩu Wi-Fi với người được phép đọc. Dữ liệu gốc và chỉ mục nằm ngoài Git.

Chỉ mục 1.577 đoạn, 682.224 byte dùng mã băm từ đã bỏ dấu, thứ tự từ, cụm liền kề, bí danh, chủ đề và ưu tiên nguồn. Không nạp toàn bộ đồ thị thực thể và cạnh. Số thứ tự nguồn giữ nguyên sau khi tách và lọc đoạn. Kết quả có thể thiếu ngữ cảnh do giới hạn đoạn, tách câu, từ đồng âm hoặc sai xếp hạng. Đôi lúc chip trả lời chưa đúng đối tượng, nhất là với truy vấn ngắn. Cần đọc nguồn khi dùng số liệu.

CoCo Chat 1.271.424 tham số được luyện thêm trên các ví dụ tổng hợp có tín hiệu tìm thấy hoặc thiếu bằng chứng. Mô hình nhận tối đa 10 từ có trong từ vựng từ câu hỏi và 10 từ từ đoạn tìm thấy. Mô hình sinh lời dẫn và lệnh <cite>. Chip chép nội dung đoạn đã chuẩn hóa vào câu trả lời để giữ nguyên dữ kiện. Khi lệnh trích dẫn không hợp lệ, giao diện ghi “Trích trực tiếp”. Khi không khớp trong chế độ tra cứu, máy báo chưa tìm thấy. Đây là tra cứu trích đoạn theo từ khóa với một kết quả, không tổng hợp nhiều nguồn. Không gửi câu hỏi ra Internet.

## Thiết bị

Bản ký 2026121507, app0, còn dư 193.440 byte trong phân vùng 4 MiB. Giữ app1 bản 1506. Đã kiểm digest của bản ứng dụng và chỉ mục qua USB. Chế độ đo khởi động đạt, pending=0, I2S trái 16 kHz, hai mạng chạy tự kiểm. Chat còn trống 2.290.140 byte PSRAM sau khi tải chỉ mục, trọng số FP32 và KV cache. Phiên chat đầu tiên xác minh SHA-256 của chỉ mục khi khởi động.

Trước khi ghi, đã kiểm toàn bộ 0x7e0000 byte pcmdata khớp bản sao lưu. 54 fixture kết thúc tại địa chỉ 0xd9af4c, trước phần trống dùng cho kho từ 0xda0000. Chỉ mục không nằm trong hai phân vùng ứng dụng. Gói OTA chỉ chứa firmware và digest mong đợi. Khi lập trình một board khác phải kiểm tra sơ đồ phân vùng, sao lưu và xác minh vùng trống trước khi nạp riêng chỉ mục. Không ghi tệp .ota.bin trực tiếp bằng esptool.

## Kiểm chứng và tái tạo

Tệp device.json ghi 13 lượt trên phần cứng qua USB, gồm 9 trích dẫn, 2 lượt báo thiếu và 2 lượt hội thoại. Cả 9 đoạn trích và nguồn đều khớp C++ trên WSL, trung vị 2.644 ms tính trên chip. Đây là kiểm thử tích hợp với các ví dụ đã chọn. Chưa đo độ chính xác hỏi đáp trên bộ câu độc lập. 52 kiểm thử phần mềm đạt trên WSL.

Chạy trên WSL với thư mục riêng chứa manifest.json và knowledge.json hoặc knowledge.json.gz. Mẫu lệnh dưới đây giả định SNAPSHOT trỏ tới thư mục ấy.

```sh
.venv/bin/python scripts/build_knowledge.py "$SNAPSHOT/manifest.json" "$SNAPSHOT/knowledge.bin" "$SNAPSHOT/kb_digest.h"
cmp "$SNAPSHOT/kb_digest.h" firmware/esp32s3_resume/kb_digest.h
.venv/bin/python scripts/restore_chat.py firmware/esp32s3_resume/chat_weights.cpp
.venv/bin/python -m pytest -q tests
```

Đổi kho cần tạo lại kb_digest.h, biên dịch và ký phiên bản mới, sau đó đồng bộ cả chỉ mục. Cờ `--reader` trong scripts/train_chat_vi.py dùng khi luyện lại mô hình trên GPU. Đổi nội dung tài liệu cùng cấu trúc không yêu cầu huấn luyện lại. Chỉ mục có quy tắc dành cho 7 nguồn này. Nếu thay nguồn, rà lại quy tắc và kiểm thử đoạn trích.
