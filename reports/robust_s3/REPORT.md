# CoCo · Ổn định quyết định khi gõ tay · 15/12/2026

**Firmware 2026121503** chạy trên ESP32-S3 thực ở app0. Đã xác minh USB và MAC trước khi cập nhật. Ghi ứng dụng bằng USB vào phân vùng dự phòng, đối chiếu nội dung flash rồi chỉ đổi sector lựa chọn dành cho app0 sang trạng thái thử bản mới. App1 giữ bản 2026121502 và bản ghi boot cũ. Chip đã tự xác nhận sau khi DMA và cả hai mạng Float32 chạy được. Bảng phân vùng và khóa tin cậy không đổi. Đã tạo gói OTA có chữ ký, chưa tải bản 1503 bằng iPhone. Máy đã cài bản này cần gói có phiên bản cao hơn.

## Thao tác

- Chạy `~/.espressif/python_env/idf5.0_py3.9_env/bin/python scripts/live_fruit.py --port /dev/cu.usbmodem1101 --fruit 1` từ repo trên Mac. Kiểm tra cổng mỗi lần cắm lại. Đổi mã cho từng trái.
- Gõ 5 lần cách nhau khoảng 0,7 giây. Chờ nửa giây trước lần đầu và sau lần cuối. Mỗi lượt thu tối đa 20 giây. Nếu cần thêm, tiếp tục **cùng trái** trong 60 giây. Hủy bằng Ctrl+C trước khi đổi trái. Khi hết hạn, bắt đầu lại. Bộ đệm giữ tối đa 7 cửa sổ đạt yêu cầu.
- Trước lần thứ 7, các phiếu Spatial8k phải đồng nhất. Phiếu hòa không tính là ủng hộ. Khi đủ 7, cần tối thiểu 6 phiếu cùng lớp. Giữ điều kiện điểm trung bình ≥0,65, chênh lệch ≥0,20 và lớp trung bình của mô hình gốc phải khớp. Nếu chưa đạt, trả −1. Chỉ tính điểm của lần gõ mới.
- Từ chối mã trái âm, bằng 0, vượt uint32 hoặc chứa ký tự thừa. Khi quá hạn thu hoặc chờ, chương trình tự xóa trạng thái và đặc trưng cũ. Vòng đệm I2S 30 giây luôn tách riêng khỏi bộ đệm phiên.

## So sánh trên dữ liệu phát triển

| Điều kiện | Đúng trong các lượt có kết luận | Tỷ lệ trả nhãn | Sai trên toàn bộ lượt |
|---|---:|---:|---:|
| Sạch, 1502 | 90,56% | 59,74% | 5,64% |
| Sạch, 1503 | 91,96% | 55,00% | 4,42% |
| Nhiễu 15 dB, 1502 | 87,61% | 48,18% | 5,97% |
| Nhiễu 15 dB, 1503 | 91,07% | 39,79% | 3,56% |

Mục tiêu ưu tiên ít kết luận sai. Khi tính trên tất cả lượt kể cả từ chối, số kết luận đúng cũng giảm, từ 54,10% xuống 50,57% trên âm sạch và từ 42,21% xuống 36,24% khi có nhiễu. Lợi ích không đều. Trên âm sạch, tỷ lệ đúng trong các lượt có kết luận của nhóm chín giảm từ 76,34% xuống 75,34%. Chỉ có 7 trái non, nhóm này được trả nhãn khoảng 20,65% số lượt sạch. Cần thêm trái non và chín có nhãn thật.

Dùng dự đoán ngoài lượt huấn luyện từ 3 phần chia theo trái, 109 trái phát triển. Mỗi trái có trọng số như nhau. Xáo thứ tự 128 lần, không lặp sự kiện trong một lượt. Mỗi lượt dùng 5 sự kiện rồi tối đa 7 nếu cần và có sẵn. Thiếu 5 tính là từ chối. Các lượt xáo thứ tự có tương quan. Dữ liệu nhiễu dùng điểm kiểm tra sức chịu nhiễu đã lưu từ lần trước. Không huấn luyện lại, không dùng 18 trái kiểm tra lịch sử. Sáu chính sách được xem xét trên cùng dữ liệu phát triển. Kết quả dùng chọn cấu hình, chưa qua bộ lọc trực tiếp trên INMP441 và chưa đo độ chính xác trên trái mới.

## Kiểm tra trên chip

- Trên nhóm đặc trưng thử trộn lớp, trước sửa 4/5 phiếu đã trả lớp 0. Sau sửa, 4/5 và 5/6 chưa kết luận, 6/7 trả lớp 0 và 5/7 trả −1. Mỗi lần thêm chỉ xử lý 1 cửa sổ khoảng 220 ms. Nhóm này chỉ kiểm tra logic.
- Phiên thu bỏ dở 20,7 giây từng chặn trái kế tiếp. Sau sửa phiên mới bắt đầu với 0 mẫu cũ. Lệnh kết thúc muộn của trái trước bị từ chối. Thử chờ thêm 60,6 giây rồi tiếp tục trả lỗi hết hạn. Hai đỉnh nền trong lượt 7 giây bị bộ lọc phổ loại, không suy luận.
- Đối chiếu 3 lần reset, 30 cặp chạy tuần tự và 30 cặp chạy song song, 12 đoạn phát lại và hai phiên nền ngắn. Xem `summary.json`, `validation.json` cùng các log. Trung vị tính 5 và 7 đặc trưng đã lưu là 1,100 và 1,540 giây. Không ghi nhận lỗi đọc hay tràn DMA. Đã vào và thoát chế độ OTA qua lệnh USB, kiểm tra mật khẩu giữ nguyên và micro hoạt động lại. Bộ kiểm thử WSL đạt 41 bài, 18 cảnh báo.
- Tái lập bằng `scripts/robust_policy.py` với cache các lượt chia, `scripts/robust_usb.py` với tệp dual.f32 và `scripts/report_dual_core.py --robust` trên WSL với cache phần cứng. Chi tiết bản trước ở `reports/ota/REPORT.md`. Bản phát hành kế tiếp cần tăng COCO_RELEASE lên ít nhất 2026121504 và ký lại bằng khóa WSL.

Bước tiếp theo là thu các phiên gõ tay có mã trái, nhãn kiểm chứng sau khi mở trái và ghi chú môi trường. Giữ riêng toàn bộ bản ghi của từng trái trong cùng phần chia. Cần báo cáo tỷ lệ trả nhãn cùng tỷ lệ sai cho từng nhóm độ chín trên trái chưa dùng chọn cấu hình.
