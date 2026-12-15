# CoCo · Gõ trực tiếp trên ESP32-S3 · 15/12/2026

**Firmware hiện tại** nằm trong `artifacts/live_taps/`. Chip đã xác minh ứng dụng
731.664 byte sau khi ghi ở 0x10000. Bảng phân vùng giữ nguyên. Phiên bản ở
`artifacts/antigravity_resume/esp32/` là bản trước khi tích hợp đường gõ trực tiếp.
SHA-256 của ứng dụng mới là `d553a04a4d775d854bff83d9029724fb39184ed781d97441add8be1973a48f18`.

## Cách dùng khi có trái

Trên Mac đã cắm board, mở Terminal và chạy lệnh sau.

```sh
cd ~/Documents/CoCo
~/.espressif/python_env/idf5.0_py3.9_env/bin/python scripts/live_fruit.py --port /dev/cu.usbmodem101 --fruit 1
```

1. Dùng mã số riêng cho từng trái. Nhấn Enter, chờ nửa giây rồi gõ tay 5 lần.
   Cách nhau khoảng 0,7 giây, giữ vị trí micro ổn định.
2. Chờ nửa giây sau lần cuối rồi nhấn Enter. Mỗi lượt thu tối đa 20 giây.
   Khi thiếu cửa sổ đạt yêu cầu, chương trình báo cần gõ thêm bao nhiêu lần.
3. Nếu kết quả chưa đủ đồng thuận thì gõ thêm trên **cùng trái**, tối đa 7 cửa sổ hợp lệ.
   Khi vẫn chưa chắc chắn, chip trả lớp −1. Ctrl+C để hủy. Sau khi mất kết nối,
   dùng `--cancel` thay cho `--fruit 1` để bỏ phiên cũ trước khi đổi trái.

## Những gì đã kiểm tra

| Phép đo | Kết quả | Phạm vi |
|---|---|---|
| Hai WAV nền thật, mỗi tệp 3 giây | 8 đỉnh với bộ cũ, 0 với bộ mới | WSL, dữ liệu từ INMP441 |
| Hai lượt nghe nền mới | 0 sự kiện, 0 lần suy luận, lớp −1 | ESP32-S3, mỗi lượt khoảng 1,1 giây |
| 12 đoạn đối chiếu qua USB | 12/12 khớp thời điểm và số sự kiện qua lọc | 6 bản ghi dừa, 4 tiếng ồn, 2 nền PCM16 |
| 5 và 7 cửa sổ lưu sẵn | 672 và 940 ms | DSP và suy luận trên chip, mỗi cỡ đo một lần |
| Điểm trung bình của các cửa sổ | Sai lệch tuyệt đối tối đa 6,13 × 10⁻⁷ so với PC | Không gồm chờ gõ, thu và tìm đỉnh |
| Tràn DMA, lỗi đọc | 0, 0 | Lượt kiểm tra USB trên firmware mới |
| Kiểm thử WSL | 34 đạt | Gồm trạng thái phiên, giữ điểm cũ, lỗi, dội và tràn |

Trong 327 bản ghi phát triển, bước kiểm tra biên độ và thời gian giữ 885 ứng viên
từ 314 tệp. Nó yêu cầu đỉnh RMS cao hơn nền ít nhất 6 lần, có pha tăng và suy giảm,
đủ cửa sổ 200 ms và cách đỉnh khác ít nhất 320 ms. Tín hiệu bão hòa hoặc có chuỗi
từ 32 mẫu bằng 0 liên tiếp bị loại. Các ngưỡng này vẫn cần kiểm tra khi gõ thật.

Bộ lọc phổ dùng 80 trọng số và 1 hệ số chặn float32, tổng cộng 324 byte tham số.
Nó so sánh phổ đầu và cuối cửa sổ, tận dụng đặc trưng log-mel của mạng chính.
Tập huấn luyện bộ lọc sử dụng nguồn bản ghi để phân biệt tiếng dừa với tiếng môi
trường. Kiểm tra chéo chia theo trái và nguồn tiếng ồn. Bản ghi trùng không được
chia sang hai nhóm. Không thay trọng số mạng phân loại độ chín.

- Trong 3 lượt kiểm tra chéo, bộ lọc phổ giữ 863/885 ứng viên từ tệp dừa (97,5%).
  Tổng cộng 310/327 tệp dừa còn ít nhất một sự kiện. Chưa có nhãn gõ thủ công.
- Với 256 đoạn ESC-50 dùng trong kiểm tra chéo, 114 ứng viên nhiễu giảm còn 24.
  Số đoạn nhiễu có ít nhất 5 ứng viên giảm từ 5 xuống 1. Đây là số đếm sự kiện,
  chưa xác nhận chip sẽ phát nhãn cho đoạn còn lại.
- Trên 64 đoạn ESC-50 đã xem khi chẩn đoán, mỗi đoạn lấy 3 giây đầu, bộ cũ chọn
  235 đỉnh. Sau lọc thời gian còn 40, sau lọc phổ còn 0. Tập này đã dùng để
  phát hiện điểm yếu nên cần kiểm chứng thêm bằng âm thanh độc lập.

## Giới hạn và kế hoạch

Hai bộ dữ liệu có thể khác loại micro. Bộ lọc có thể học đặc tính thiết bị và
loại nhầm tiếng gõ thật. 18 trái kiểm tra cũ được giữ riêng, không đánh giá lại
trong lần này. Kết quả 14/18 trước đây chỉ mô tả phiên bản cũ. Chưa đo độ chính
xác phân loại độ chín của toàn bộ đường thu trực tiếp.

Tiếp theo, thu âm theo trái và phiên, đánh dấu thời điểm gõ, bổ sung tiếng nói,
va chạm bàn và tiếng gõ vật khác làm mẫu âm. Chia theo trái và thiết bị. Đo tỷ lệ
bỏ sót từng lần gõ, số phiên nền bị phát nhãn, tỷ lệ từ chối và macro F1 trên
trái có nhãn độc lập. Không dùng dự đoán làm nhãn chuẩn.

## Tái lập

Chạy trong WSL với dữ liệu và môi trường sẵn có tại /home/billy/CoCo.

```sh
.venv/bin/python scripts/train_tap_gate.py
.venv/bin/python scripts/evaluate_live_taps.py
CUDA_VISIBLE_DEVICES='' .venv/bin/python scripts/live_cache_fixture.py
CUDA_VISIBLE_DEVICES='' .venv/bin/python -m pytest -q
```

Chuyển `check.bin`, `expected.json`, `windows.f32` từ thư mục ngoài Git
`/home/billy/CoCo-training-cache/live-taps` đến máy nối USB. Chạy
`scripts/live_fruit.py --port PORT --verify DIR` bằng Python có pyserial.
Chép usb.json và usb.log về thư mục trên rồi chạy `scripts/report_live_taps.py`
trong WSL với bản build và nhật ký nạp tương ứng. Xem `hardware.json`,
`tap_gate.json` và `development.json` để đối chiếu số đo.
