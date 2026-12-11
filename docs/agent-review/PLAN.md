# Plan thực hiện và các mốc kiểm tra

Các pha dưới đây là kế hoạch, không phải những việc đã hoàn tất. Agent phân tích có thể đề xuất thay đổi thứ tự nếu kèm lý do và bằng chứng.

| Pha | Việc cần làm | Đầu ra cần kiểm tra | Điều kiện chuyển pha |
| --- | --- | --- | --- |
| P0 — Audit | So source, split, nhãn, provenance, feature/onset, báo cáo, web và firmware | Audit có file:dòng; bảng rủi ro và lỗi tái lập | Thống nhất baseline thật và không rò rỉ theo trái |
| P1 — Baseline | Tái lập float32 gốc; kiểm tra preprocessing; thống kê sai theo trái | Model/hash, split manifest, metrics và môi trường | Không ghi đè baseline; kết quả lệch phải giải thích |
| P2 — Sự kiện gõ | Audit WAV 3 s, thiết kế detector và cửa sổ ứng viên bằng train | Segment manifest: source WAV, fruit, offset, chất lượng; báo tỷ lệ bỏ sự kiện | Không dùng test label chọn detector; mọi sự kiện cùng trái cùng split |
| P3 — Teacher | CLAP frozen + MLP; optional YAMNet; so baseline cùng grouped CV | OOF prediction theo sự kiện và trái, config/hash, class metrics | Cải thiện có ý nghĩa thực dụng; không chỉ tăng accuracy lớp đông |
| P4 — Tập micro đích | Thu nhiều trái có nhãn thật, 5–7 gõ/trái, nhiều điều kiện | Protocol, ground truth, manifest, split theo trái/ngày/device | Có calibration và confirmation mới không trùng train |
| P5 — Student | CNN đa tỉ lệ / distillation float32 nếu teacher tốt | Pareto quality–RAM–latency; loss so teacher | Student đạt yêu cầu chất lượng trước khi ép tài nguyên |
| P6 — Luồng thu thật | I2S/ADC, PCM ring, onset, quality flags, float feature extraction, session, BLE | Test PCM fixture và tap thật; log drop/overflow/cancel | Đối chiếu feature PC↔ESP32, không trộn trái hay mất mẫu im lặng |
| P7 — Calibration | Chọn ngưỡng confidence/margin/agreement, chính sách hỏi gõ thêm | Coverage–error curve từ calibration/OOF, policy cố định | Không tinh chỉnh theo confirmation/test |
| P8 — Nghiệm thu | Chạy một lần trên confirmation đóng băng, đo trên thiết bị thật | Fruit metrics, recall từng lớp, khoảng tin cậy, lỗi ngoại lệ, firmware hash | Đạt mục tiêu được người dùng chốt; thất bại báo đúng |

P4 có thể làm song song thời gian chờ nghiên cứu P2–P3; đây là thứ tự công việc, không phải chỉ thị tự spawn agent. Huấn luyện và evaluation vẫn theo `AGENTS.md` trên Windows/WSL.

## Protocol thu dữ liệu cần thiết kế

- Mỗi trái có ID duy nhất, giống dừa, trạng thái vỏ/gá lắp, micro, vị trí và cách gõ, ngày/phiên và nhãn có nguồn xác nhận.
- Ghi PCM chưa chuẩn hóa, đủ trước/sau mỗi tiếng gõ; lưu riêng từng sự kiện và liên kết WAV gốc. Không chỉ lưu spectrogram hoặc nhãn dự đoán.
- Phân biệt thiếu onset, clip, gõ kép/quá gần, tiếng nói/tiếng va chạm và tín hiệu yếu. Ngưỡng cần học/hiệu chỉnh từ train/calibration phù hợp.
- Hướng dẫn người dùng cách gõ nhất quán trước; sau đó kiểm thử thêm biến thiên thực tế. Không suy ra 7 gõ cùng vị trí là 7 quan sát độc lập hoàn toàn.
- Định nghĩa nhãn mature bằng tiêu chí đo/quan sát được; ghi bất đồng nhãn thay vì ép về 3 lớp chỉ theo ngày tuổi.

## Kiểm thử quan trọng cho pipeline mới

- Split đúng theo trái, augmentation/scaler không nhìn validation/test.
- Trùng sample ID, fruit ID, reconnect/reset, thiếu/sai thứ tự packet, queue đầy và thu trong lúc infer.
- Dữ liệu float32 trong cache không bị hạ xuống int8; mỗi Invoke nạp lại input vì arena có thể tái sử dụng vùng input.
- Detector/DSP chạy giống PC và chip: sample rate, high-pass, padding, windowing, log-mel scale/shape, normalization và quantization bằng không trong nhánh float32.
- I2S không mất mẫu khi infer; đo queue depth, dropped sample/tap và high-water memory.
- Chỉ chốt sau khi có đủ dữ liệu và mọi cửa sổ đang chờ đã xử lý; 7 gõ mâu thuẫn vẫn có thể “cần đo lại”.
- Watchdog, khởi động lại, model corrupt/decompression/hash mismatch, cấp phát thất bại; không trả label khi inference lỗi.
- Độ trễ tách phần acquisition, DSP, Invoke, aggregate, BLE/UI; báo tap-to-result thật khi có micro.

## Deliverables cho agent đề xuất

1. Audit và danh sách câu hỏi thiếu dữ kiện, có mức ưu tiên.
2. Bảng ứng viên và baseline theo cùng nhóm split; chỉ số nào chưa đo phải ghi rõ.
3. Spec segment/dataset manifest và protocol thu dữ liệu đích.
4. Thiết kế student/triển khai float32 có ước lượng rồi phép đo resource.
5. Lịch thí nghiệm theo dependency, lệnh tái lập, chi phí compute/storage và điều kiện dừng.
6. Đề xuất tiêu chí nghiệm thu theo trái, coverage và recall từng lớp; không lấy kết quả benchmark làm cam kết sản phẩm.
