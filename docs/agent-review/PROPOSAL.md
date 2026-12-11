# Proposal: tăng độ chính xác theo trái và triển khai float32 trên ESP32-S3

## Vấn đề cần giải quyết

Model hiện tại chạy vừa ESP32 và phép triển khai đã đối chiếu với float32 gốc. Giới hạn chính còn lại là chất lượng phân loại và khả năng chuyển sang micro thực. Accuracy tổng 77,78% trên 18 trái test cũ che đi lớp mature chỉ đúng 2/5 trái. Mức này chưa đủ để cam kết thiết bị chính xác trong vận hành.

Nén lossless giảm dung lượng lưu model 17,1%, không làm tăng accuracy hay giảm kích thước model sau giải nén. Cache hiện tại chỉ bảo toàn cửa sổ đặc trưng và gộp score; chưa có capture I2S, endpoint/onset, xử lý nhiễu, BLE điều khiển phiên hoặc kiểm định chất lượng âm thanh trên thiết bị.

## Giả thuyết ưu tiên

**H1 — Khai thác đủ tiếng gõ trong mỗi trái.** Pipeline hiện dùng một cửa sổ từ một WAV. Cần audit sự kiện âm thanh trong WAV, tách nhiều tiếng gõ thực có chất lượng, giữ nhóm theo trái, rồi so sánh quyết định theo trái. Không coi các sự kiện trong cùng trái là mẫu độc lập để chia train/test.

**H2 — Biểu diễn âm thanh học trước hữu ích hơn CNN học từ tập nhỏ.** Thử frozen CLAP encoder + MLP regularized như một benchmark trên Windows. So thêm YAMNet + head nhẹ nếu có ngân sách. Đây là ứng viên, chưa phải model mới đã huấn luyện hoặc đã cải thiện dự án.

Một nghiên cứu công bố tháng 9/2026 báo cáo CLAP + MLP và tổng hợp nhiều sự kiện đạt fruit-level balanced accuracy 93,06% trên 38 trái test của cách chia riêng. Chỉ số này khác accuracy 77,78% của CoCo và không so trực tiếp được; không được hứa CoCo sẽ đạt 93%. Nghiên cứu không xác nhận CLAP chạy trên ESP32.

**H3 — Model nhỏ học theo model lớn có thể đủ tốt cho ESP32.** Chỉ thử distillation sau khi benchmark CLAP thực sự tốt hơn trên grouped development evaluation. Huấn luyện student float32 bằng nhãn thật + soft target của teacher trên train của từng fold. Không dùng soft target trên test để huấn luyện. Distillation có thể làm mất cải thiện của teacher; phải đo lại và có quyền bác bỏ.

**H4 — Micro và điều kiện gõ quyết định khả năng dùng thật.** Dữ liệu từ micro và gá lắp thực phải có trước nghiệm thu. Thêm nhiều trái non, nhiều ngày, người gõ, vị trí gõ và môi trường; định nghĩa ground truth rõ ràng, có kiểm tra sau mở trái khi khả thi. Không tự biến các metadata minh họa thành nhãn đo.

## Các phương án

| Phương án | Vai trò | Lợi ích cần kiểm chứng | Rủi ro / giới hạn |
| --- | --- | --- | --- |
| Ensemble CNN float32 hiện tại | Baseline cố định | Có phép đo trên chip | Mature recall yếu, chưa có micro thật |
| CLAP frozen + MLP + tổng hợp sự kiện | Teacher / benchmark Windows | Khai thác pretrained audio và nhiều lần gõ | Không giả định vừa ESP32 hoặc tốt hơn trên dữ liệu đích |
| YAMNet embeddings + head nhỏ | Benchmark transfer-learning phụ | So sánh với encoder nhẹ hơn | Cần kiểm tra cửa sổ âm thanh và chi phí thực |
| CNN đa tỉ lệ / student distillation float32 | Ứng viên triển khai ESP32 | Học cấu trúc phổ/thời gian và teacher | Có thể overfit hoặc mất chất lượng khi thu nhỏ |
| Chỉ tăng số model trong ensemble | Thí nghiệm phụ | Giảm một phần phương sai | Không khắc phục được sai lệch micro; tốn RAM/thời gian |

Các kiến trúc đã thử: CNN frequency mean CV macro-F1 0,6824; residual 0,6338; MLP 0,6054; depthwise 0,5578. Các số đó là lịch sử kiểm tra chéo 3 fold, chưa phải kết quả cho CLAP hoặc student.

## Thiết kế đánh giá

1. Tách theo fruit_id từ trước khi tạo sự kiện/augmentation; cùng trái ở mọi vị trí/ngày phải cùng nhóm. Kiểm tra duplicate WAV/sự kiện bằng hash và nguồn thu.
2. Dùng grouped development CV cho lựa chọn pipeline/kiến trúc; cân nhắc outer evaluation khi ngân sách cho phép vì early stopping và lựa chọn trên cùng CV có thể lạc quan.
3. Fit scaler, augmentation noise calibration, class weighting và teacher/student chỉ từ train phù hợp của từng fold. Validation chỉ chọn cấu hình. Khóa cấu hình trước test cuối.
4. Hiệu chỉnh score và ngưỡng đo lại từ OOF development predictions hoặc tập calibration mới tách biệt; test không dùng chọn ngưỡng.
5. Đánh giá theo trái: accuracy, balanced accuracy, macro-F1, recall từng lớp; báo số trái thật và khoảng tin cậy resample theo trái. Đo cả tỷ lệ nhận kết quả, tỷ lệ đo lại và tỷ lệ sai trong số được chấp nhận.
6. Có tập xác nhận mới từ micro đích. Bộ test cũ chỉ dùng so sánh lịch sử, phải ghi rõ đã tái sử dụng.

Các ngưỡng cache hiện tại (tối thiểu 5 mẫu, winning mean score 0,65, margin 0,20, agreement 0,80) là mặc định kỹ thuật, chưa calibrated và không diễn giải thành xác suất đúng. Nhiều lần gõ cùng sai hệ thống vẫn có thể đồng thuận sai.

## Tài nguyên và tiêu chí triển khai

Giữ float32 theo yêu cầu người dùng. Đo cả model trên flash, model/weights trong PSRAM, tensor arena, buffer PCM, feature cache, stack, DMA staging, BLE và khoảng trống OTA. Không đặt mục tiêu “lấp đầy RAM/flash”; chọn model tốt nhất vượt kiểm định với đủ headroom. Bản kiểm thử hiện dùng app partition 1.310.720 byte dù tổng flash là 16 MB — agent phải tính budget theo partition thực tế.

CLAP là benchmark Windows trước. Nếu cần runtime trên PC để giữ chất lượng thì đó là thay đổi kiến trúc sản phẩm, cần trình bày rõ cho người dùng; không âm thầm biến thiết bị offline thành client mạng. Student chỉ được triển khai sau đối chiếu chất lượng và kiểm tra trên chip.

Độ trễ cho phép là định hướng “có thể chờ”; khoảng 1–3 s sau thu 5–7 lần gõ là mốc thiết kế ban đầu, chưa phải SLA đã đo cho pipeline thu âm đầy đủ. Không giảm chất lượng chỉ để đạt latency thấp hơn.

## Điều kiện ra quyết định

- Giữ baseline nếu phương án mới chưa chứng minh tốt hơn trên grouped evaluation.
- Ưu tiên tăng recall lớp mature và premature; không chọn chỉ vì accuracy tổng cao do lớp overmature đông.
- Không công bố 90%, 95% hay 99% như cam kết. Nếu cần một ngưỡng nghiệm thu, đề xuất cụ thể kèm số trái xác nhận, coverage và khoảng tin cậy để người dùng chốt.
- Nếu teacher tốt nhưng student kém, báo đúng sự đánh đổi và giữ hướng nghiên cứu; không gọi việc nén/biên dịch đạt là rollout chất lượng đạt.

## Nguồn tham khảo

- Nghiên cứu CLAP và nhiều sự kiện theo trái: https://www.mdpi.com/2624-7402/8/9/395
- YAMNet transfer learning chính thức: https://www.tensorflow.org/tutorials/audio/transfer_learning_audio
- Nguồn Caladcad được importer sử dụng: https://data.mendeley.com/datasets/hxh8kd3snj
- Bằng chứng nội bộ: `reports/architecture_search/`, `reports/esp32s3_float/`, `reports/esp32s3_buffered/`.
