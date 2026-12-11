# Prompt đưa cho agent phân tích

Bạn đang review dự án CoCo phân loại độ chín dừa bằng âm thanh gõ trên ESP32-S3. Đọc `AGENTS.md` và toàn bộ `docs/agent-review/` trước khi kết luận. Nhiệm vụ lượt này là audit và phản biện kỹ thuật; nếu được yêu cầu chạy thí nghiệm, tuân thủ nơi chạy Windows/Ubuntu WSL và ghi rõ phép đo PC hay thiết bị thật.

## Yêu cầu người dùng

- Ưu tiên độ chính xác/robustness theo trái, chấp nhận 5–7 lần gõ và thời gian chờ sau đó.
- Không dùng int8 làm định dạng triển khai mới. Baseline hiện tại là full float32 được nén lossless khi lưu trữ, giải nén vào PSRAM khi boot.
- Hardware đã xác minh: ESP32-S3 rev 0.2, 16 MB flash / 8 MB OPI PSRAM. Chưa gắn micro; chưa có kết quả tiếng gõ thật trên ESP32.
- Cần tìm hướng thực sự tốt hơn baseline hiện có. Đừng mặc định model lớn hơn, cache nhiều hơn hoặc confidence cao hơn nghĩa là chính xác hơn.

## Câu hỏi phải trả lời bằng bằng chứng

1. Accuracy 77,78% được tính ở cấp nào? Các ma trận nhầm lẫn, macro-F1 và số trái mỗi lớp có khớp source/prediction không? 54/54 vector trên chip khác gì 100% phân loại đúng?
2. Split có disjoint theo trái xuyên qua segment/augmentation/calibration không? Có duplicate, nhãn minh họa, proxy label hay test reuse gây lạc quan không?
3. Pipeline hiện bỏ bao nhiêu thông tin khi chọn cửa sổ 200 ms từ WAV 3 s? Kiểm tra code và dữ liệu, không giả định có đủ nhiều tiếng gõ độc lập trong mỗi WAV.
4. CLAP + MLP/multi-event có phải ứng viên phù hợp? Nêu cách tái lập và kiểm soát so sánh; không đem 93,06% balanced accuracy của paper khác so thẳng với accuracy dự án.
5. Nếu teacher tốt hơn, student float32 có thể giữ mức cải thiện trên ESP32 không? Đề xuất ít ứng viên, budget cụ thể và tiêu chí bác bỏ.
6. Feature cache, state machine, acquisition, DSP, BLE và web đã nối đến đâu? Phân biệt source có API với luồng phần cứng đã chạy. Web snapshot nằm ngoài Git có ảnh hưởng gì đến khả năng tái lập?
7. Các ngưỡng quyết định hiện tại đã calibrated chưa? Làm sao đo accepted error/coverage và tránh chốt sai nhưng rất tự tin khi đổi micro/môi trường?
8. Dữ liệu nào phải thu thêm trước khi nghiệm thu? Ground truth và số trái độc lập cần thiết nên được định nghĩa ra sao?

## Định dạng đầu ra

- Đầu tiên: kết luận 5–10 dòng, nêu điều chắc chắn, điều chưa biết và lựa chọn ưu tiên.
- Findings theo mức ưu tiên; mỗi finding có đường dẫn:dòng, bằng chứng, tác động, cách sửa và cách kiểm chứng.
- Bảng so sánh baseline/ứng viên với các cột: dữ liệu/split, metric cấp trái, độ bất định, resource thực hay ước lượng, trạng thái đã/chưa chạy.
- Plan thí nghiệm ngắn, theo dependency; không thay code hoặc deploy chỉ để tạo cảm giác tiến triển khi chưa có nhãn/dữ liệu cần thiết.
- Chỉ ra mọi mâu thuẫn trong các báo cáo lịch sử với trạng thái hiện hành; ưu tiên log thô và hash thay vì diễn giải cũ.
- Không bịa chỉ số, không lấy synthetic audio làm kết quả dữ liệu thật, không hứa 95–99% khi chưa có confirmation set.

Nếu gói reproduction chưa được giải nén hoặc môi trường không có dependency, vẫn review tĩnh được nhưng phải chỉ rõ các kết luận chưa tái lập bằng chạy code.
