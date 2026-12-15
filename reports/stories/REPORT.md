# CoCo · Chat tiếng Việt và viết truyện trên ESP32-S3 · 15/12/2026

## Dùng thử

- Board đang chạy firmware 2026121505. Để mở chat từ chế độ đo khi rảnh, giữ BOOT khoảng 1,5 giây rồi thả (ít nhất 1 giây và dưới 2,5 giây). Chờ khoảng 4 giây. Không giữ BOOT lúc cấp nguồn.
- Điện thoại hoặc máy tính kết nối Wi-Fi **CoCo-78C8** và mở [trang của ESP32](http://192.168.4.1/). Giữ kết nối khi thiết bị báo không có internet. Mật khẩu riêng đã lưu trên Mac và nằm ngoài gói.
- Mac có thể dùng [localhost](http://localhost:8791/?vi=1505#demo). Bộ chuyển tiếp Python chỉ lắng nghe ở 127.0.0.1. Khi có tuyến trực tiếp đến 192.168.4.1 trong mạng 192.168.4.x và HTML khớp, nó chọn Wi-Fi. Khi dùng mạng khác, nó gửi câu hỏi qua USB đến đúng serial của board. Trên ESP32, lệnh LM GEN đi qua chính máy chủ HTTP cục bộ. Mac chỉ chuyển tiếp, không tải trọng số hay chạy suy luận. Có thể yêu cầu chỉ dùng Wi-Fi với tùy chọn --wifi.
- Mỗi câu độc lập. Thử “Bạn là ai?”, “Bạn đang chạy ở đâu?”, “Gõ dừa mấy lần?” hoặc chuyển sang truyện tiếng Anh và chọn “A little cat”. Mỗi lượt tiếng Việt tối đa 18 từ, 158 byte UTF-8. Truyện dùng tối đa 64 ký tự ASCII đầu vào và 60 token sinh thêm.
- Khi chat, micro và hai bộ phân loại dừa tạm dừng. Giữ BOOT 3 giây rồi thả để trở về chế độ đo. Sau 30 phút không sử dụng, máy cũng trở về chế độ đo. Từ chế độ đo, giữ BOOT 3 giây để vào OTA. Mở lại chat bằng cách giữ 1,5 giây. Cổng nối tiếp 115200 hỗ trợ LM START từ chế độ đo, LM INFO và LM STOP trong chế độ chat.
- Mac đã mở bộ chuyển tiếp cho phiên làm việc. Chạy `launchctl remove local.coco.stories.8791` để dừng. Để mở lại từ repo, chạy `~/.espressif/python_env/idf5.0_py3.9_env/bin/python scripts/stories_local.py` khi board đang ở chế độ chat.

## Mô hình và giới hạn

Hai Transformer nhỏ chạy từng mô hình một, 260.032 tham số Float32 mỗi mô hình, 5 tầng, 8 đầu chú ý, 4 đầu KV, chiều 64. Mỗi lần gọi đọc trực tiếp trọng số từ flash, dùng chung bộ đệm KV 163.840 byte trong PSRAM, tính lần lượt từng token. Mỗi câu hỏi bắt đầu từ đầu, không dùng hội thoại trước. Không có API mô hình từ xa hay tra bảng câu trả lời trong firmware.

CoCo-VI học từ 4.988 chuỗi luyện tập có nhiều câu lặp và biến thể tạo từ các nhóm câu tự soạn trong scripts/stories_vi.txt. Huấn luyện trên RTX 3070 bằng TensorFlow, 1.450 bước. Dữ liệu chỉ đủ cho vài chủ đề như chào hỏi, phần cứng và cách sử dụng máy đo. Mô hình có thể lặp, đoán sai hoặc trả lời không đúng ý. Ví dụ thử trên WSL, “bạn biết làm những gì” trả lời chưa biết. Không có đánh giá độc lập về khả năng hội thoại tổng quát. Đây là demo mô hình ngôn ngữ rất nhỏ, không tương đương chatbot đa dụng hàng tỷ tham số.

Chế độ truyện tiếng Anh dùng [Stories260K của Karpathy](https://huggingface.co/karpathy/tinyllamas/tree/main/stories260K) theo [llama2.c](https://github.com/karpathy/llama2.c). Giấy phép MIT nằm trong docs/tinyllamas-LICENSE.txt. Trọng số gốc được kiểm tra SHA-256 trước khi chuyển sang mã C++.

## Bằng chứng

Bản 2026121505 dài 3.530.160 byte ở app0, dư 664.144 byte trong phân vùng 4 MiB. Đã kiểm tra mã USB, MAC và phân vùng trước khi nạp qua USB, giữ app1 bản 1504. Chip đã xác nhận khởi động, I2S và hai bộ phân loại Float32 hoạt động trong chế độ đo. Sau đó chuyển sang chế độ chat. Đã thử 8 lượt có cả đổi mô hình, đối chiếu chuỗi sinh ra trên chip với WSL. Không dùng các câu thử này để suy ra độ chính xác hội thoại. Thời gian gồm xử lý prompt và sinh token trên chip, chưa gồm thời gian hiển thị.

| Câu hỏi | Token trả lời | Token đầu | Tổng |
|---|---:|---:|---:|
| Xin chào | 12 | 160 ms | 713 ms |
| Bạn là ai? | 13 | 200 ms | 802 ms |
| Bạn đang chạy ở đâu? | 14 | 280 ms | 933 ms |
| Gõ dừa mấy lần? | 18 | 239 ms | 1.080 ms |

Mac thấy Wi-Fi CoCo-78C8 ở kênh 6, −33 dBm. Các lượt đo đi qua localhost, USB và HTTP trên chip. Chưa thử trình duyệt kết nối trực tiếp qua sóng Wi-Fi. Không bật Bluetooth. Bộ kiểm thử WSL đạt 46 bài, 18 cảnh báo.

## Tái lập trên WSL

```bash
set -e
B=/mnt/c/Users/Billy/CoCo-resume/esp32s3_resume
C=../CoCo-training-cache/s3-lm
cp firmware/esp32s3_resume/*.{cpp,h,ino,csv,ps1} "$B/"
python3 scripts/prepare_stories.py --cache "$C" --output "$B/stories_weights.cpp"
python3 scripts/restore_stories_vi.py "$B/vi_weights.cpp"
powershell.exe -NoProfile -File 'C:\Users\Billy\CoCo-resume\esp32s3_resume\build-windows.ps1' </dev/null
```

restore_stories_vi.py khôi phục đúng tensor từ gói 1505 đã kiểm tra hash. Giữ gói và từ vựng đó. Nếu muốn huấn luyện lại, tạo thư mục cache rồi chạy `.venv/bin/python scripts/train_stories_vi.py` và sao chép vi_weights.cpp mới từ cache thay cho bản khôi phục. Không đưa checkpoint thô, khóa ký hay mật khẩu vào Git. Lần phát hành tiếp theo cần tăng COCO_RELEASE, build lại và ký gói mới theo hướng dẫn OTA.
