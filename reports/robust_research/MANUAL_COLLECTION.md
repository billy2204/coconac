# Thu dữ liệu đích — gõ bằng tay

Người dùng xác nhận12/12/2026: gõ bằng tay; có micro nhưng chưa gắn. Chưa biết mã micro và chânI2S, không tự chọn pin hay khởi tạo capture giả.

1. Mỗi trái có fruit_id duy nhất suốt mọi phiên/ngày/micro. Ghi giống/vỏ còn hay đã bóc, micro_model, ngày/phiên, người gõ, dụng cụ, khoảng cách/vị trí micro và vị trí gõ. Ghi5–7 lần gõ riêng, cách nhau đủ để tiếng trước suy giảm; giữ0,5s nền trước/sau. Ưu tiên lưu raw PCM32/48kHz (giữ băng đến15kHz); nếu chỉ có16kHz phải đánh dấu bandwidth_limited, không giả là nguồn toàn băng.
2. Lưu WAV nguyên gốc, chưa peak-normalize/chưa cắt/chưa lọc. Ghi số tiếng gõ thực đã kiểm; không lấy số peak tự phát hiện thay xác nhận của người thu.
3. Nhãn maturity cần người có kinh nghiệm xác nhận và/hoặc ghi nhận sau mở trái. Ghi tiêu chí gán non/vừa/già; không dùng tuổi/nước/cơm mặc định và không ghi nhãn dự đoán vào ground truth. Không chắc thì label=unknown, giữ để đánh giá capture nhưng loại khỏi supervised training.
4. Ưu tiên thêm trái non và vừa; nhiều trái độc lập quan trọng hơn gõ lặp hàng trăm lần cùng trái. Sau protocol mẫu đầu, thu thêm nhiều ngày/người/vị trí/độ mạnh và điều kiện nền.
5. Khóa fruit_id theo development/calibration/confirmation từ đầu; mọi gõ/phiên/cửa sổ của cùng trái luôn cùng split. Ưu tiên một confirmation từ đợt thu khác, không dùng để dò model. Kiểm hash trùng và liên kết WAV nguồn trước train.
6. Log clipping, tín hiệu yếu, không thấy onset, gõ kép, tiếng nói/va chạm, hàng đợi tràn. Nếu7 gõ không đồng thuận hoặc tín hiệu lỗi thì yêu cầu đo lại, không ép nhãn. Chỉ báo độ chính xác khi có đủ ground truth và luôn báo coverage/tỷ lệ từ chối.

CSV gợi ý (để trống nếu chưa biết, không tự điền giá trị minh họa):

```csv
fruit_id,session_id,recording_path,true_label,label_source,label_verified_by,tap_count_confirmed,tapper_id,tap_tool,mic_model,sample_rate,variety,husk_state,mic_distance_cm,environment,date,split,notes
```

Model dự đoán lưu trong bảng riêng với model_hash, predicted_label, probabilities, quality_flags; không bao giờ ghi đè true_label. Chưa thu được bản ghi thực từ micro ESP32 trong lượt nghiên cứu này.
