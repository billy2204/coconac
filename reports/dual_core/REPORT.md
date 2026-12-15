# CoCo · Hai lõi ESP32-S3 · 15/12/2026

Đã nạp ứng dụng `artifacts/dual_core/esp32s3_resume.ino.bin` vào 0x10000 qua
USB Mac. Dung lượng 809.648 byte, dư 3.384.656 byte trong vùng OTA 4 MiB.
SHA-256 là `246ec3eed86bc5c7644306de22d24646b737823b01a0625cb50f2b45c4e96716`.
Đã đối chiếu bản cũ và bảng phân vùng trước khi ghi. Bootloader, phân vùng,
NVS và dữ liệu khác được giữ nguyên. Bản ứng dụng trước nằm trong `artifacts/live_taps`.

## Chế độ đang chạy

- ESP32-S3 rev 0.2, 240 MHz, flash 16 MiB và OPI PSRAM 8 MiB.
- Lõi 1 xử lý phiên, tính log-mel và chạy Spatial8k. Lõi 0 thu INMP441 qua DMA
  với ưu tiên cao hơn tác vụ chạy ensemble gốc gồm 3 CNN.
- Mỗi model dùng một vùng nhớ riêng trong RAM nội. Hai bộ trọng số được giải
  nén nguyên vẹn vào PSRAM và kiểm tra SHA-256. Mọi phép suy luận giữ float32.
- Bộ đệm micro 30 giây vẫn chạy liên tục. Mỗi đoạn gõ được phép dài tối đa
  20 giây. Giữ 5–7 cửa sổ hợp lệ. Chỉ tính thêm điểm cho các lần gõ mới.
- Spatial8k cần đạt ngưỡng điểm 0,65, chênh lệch 0,20 và đồng thuận 80%.
  Ensemble gốc phải xác nhận cùng lớp theo điểm trung bình. Nếu bất đồng sau
  5 lần thì có thể gõ thêm 2 lần. Nếu vẫn bất đồng, trả lớp −1.

## Số đo trên chip

| Phép đo | Trung vị | Số lượt |
|---|---:|---:|
| Hai model chạy tuần tự | 314,71 ms | 30 |
| Hai model chạy song song | 218,65 ms | 30 |
| Xử lý 5 cửa sổ đã lưu | 1,099 giây | 3 |
| Xử lý 7 cửa sổ đã lưu | 1,540 giây | 3 |
| Chạy tiếp 2 cửa sổ sau khi bất đồng | 0,440 giây | 3 |

Thời gian cho mỗi cặp giảm 30,5% so với chạy tuần tự. Số đo 5 và 7 cửa sổ
bao gồm suy luận và quyết định từ đặc trưng đã lưu, chưa gồm thu, phát hiện gõ
và tạo đặc trưng. Bài thử bất đồng cố ý lặp dữ liệu để kiểm tra trạng thái.
Chưa có phép đo độ chính xác trên trái gõ trực tiếp bằng micro này.

| Vị trí trọng số Spatial8k | Trung vị mỗi cặp | RAM nội trống |
|---|---:|---:|
| RAM nội | 212,23 ms | 50.340 byte |
| PSRAM (mặc định) | 218,67 ms | 140.456 byte |
| Flash | 223,19 ms | 140.456 byte |

Mỗi vị trí đo trên 30 đầu vào. Trọng số ensemble gốc luôn nằm trong PSRAM.
Chọn PSRAM cho cả hai để dành thêm khoảng 90 KB RAM nội cho USB, DMA và hệ
thống. Khi chờ, PSRAM còn 5.894.660 byte. Lúc xử lý một đoạn 20 giây, hai
bộ đệm tạm có thể cần thêm 2.720.000 byte.

Sau 3 reset, cả 150 cặp đo đều khớp lớp với TFLite trên PC, sai lệch điểm tối đa
4,17 × 10⁻⁷. Không ghi nhận tràn DMA hay lỗi đọc. Hai lần nghe nền ngắn và một
lần khoảng 19,4 giây đều trả lớp −1. Trong lần dài, bộ lọc phổ loại 2 ứng viên,
phần xử lý mất 270 ms. Các phép đối chiếu 12 đoạn phát lại và 34 kiểm thử WSL đạt.

## Vì sao dùng model gốc để kiểm tra chéo

Đánh giá phát triển trên 109 trái với 3 lượt chia nhóm. Huấn luyện lại kiến trúc
frequency bằng 3 seed trên phần train của mỗi lượt, dùng quy trình cắt âm thanh
hybrid khi train và đặc trưng causal chung khi đánh giá. So với dự đoán ngoài
tập huấn luyện đã lưu của Spatial8k. Đây là phép so sánh kiến trúc, không dùng
trọng số đã học toàn bộ 109 trái để chấm lại trên chính các trái đó.

| Chính sách | Macro F1 sạch | Macro F1 nhiễu 15 dB |
|---|---:|---:|
| Spatial8k | 0,7684 | 0,7216 |
| Frequency dùng đặc trưng chung | 0,6003 | 0,6262 |
| Trung bình 50/50 | 0,6271 | 0,7572 |
| Spatial8k 75%, frequency 25% | 0,7245 | 0,7841 |

Nhiễu được thêm sau khi cắt sự kiện. Chưa áp dụng bộ lọc phổ hay quy tắc 5–7
lần gõ trong bảng này. Trên âm sạch, hai kiến trúc đồng ý 90/109 trái và
cùng sai 13 trái. Trong 19 trường hợp bất đồng, Spatial8k đúng 12 lần.
Yêu cầu đồng thuận có thể khiến người dùng phải gõ lại cả khi Spatial8k đã
đúng. Trên dữ liệu nhiễu, hai model đồng ý 90/109 và cùng sai 16 trái.
Cần đo tỷ lệ từ chối cùng độ chính xác trên trái mới trước khi kết luận lợi ích.
Không sử dụng lại 18 trái kiểm tra lịch sử để chọn cấu hình.

## Sử dụng và kiểm tra

Trên Mac, chạy lệnh sau trong thư mục dự án khi đã có trái. Dùng mã số mới
cho từng trái. Khi chương trình yêu cầu, gõ 5 lần cách nhau khoảng 0,7 giây
rồi chờ nửa giây và nhấn Enter. Nếu cần gõ bổ sung, giữ nguyên trái đó.

```sh
~/.espressif/python_env/idf5.0_py3.9_env/bin/python scripts/live_fruit.py --port /dev/cu.usbmodem101 --fruit 1
```

Mã tái lập trên WSL gồm `scripts/dual_validation.py` để đánh giá phát triển,
`scripts/dual_assets.py` để xuất trọng số và đầu vào chuẩn. Máy nối USB chạy
`scripts/dual_usb.py`, `scripts/live_fruit.py --verify` và `scripts/dual_memory.py`.
Đối chiếu log trên WSL bằng `scripts/report_dual_core.py`. Bằng chứng trong
`reports/dual_core/`, log gốc trong thư mục dual-logs của ZIP.
