# Đề xuất cải thiện độ chính xác CoCoNac

Bước có tác động lớn nhất hiện nay là có đầu vào tiếng gõ đúng từ thiết bị. Phép đo ban đầu chỉ nhìn thấy mẫu I2S. Phân tích ngày 17/12 đã xác nhận đáp ứng đúng tần số và thời điểm ở 1 kHz và 2,2 kHz khi thu đệm, nhưng nền thấp tần vẫn lớn. Huấn luyện thêm với một đầu vào như vậy có thể học nhiễu thiết bị thay cho đặc trưng độ chín.

## Kiểm chứng đầu vào

Dùng lại ba âm thử và micro Mac làm đối chứng, đồng thời ghi rõ khoảng cách và vị trí lỗ thu, dây, nguồn và micro thật. Giữ bản PCM chưa chuẩn hóa để nhìn được mức nhiễu và clipping. Khi thay hoặc sửa phần cứng, lưu mã micro, sơ đồ chân và phiên bản firmware cùng bản ghi. Không biến mẫu thử âm hoặc nhiễu nền thành nhãn dừa.

## Dữ liệu cần bổ sung

Ưu tiên trái non và chín vừa vì tập phát triển hiện có 7/31/71 trái theo ba lớp. Thu nhiều trái độc lập thay vì chỉ tăng số lần gõ trên cùng vài trái. Dùng thao tác gõ tay 5–7 lần như quy trình thật, ghi riêng phiên và trái, khoảng cách, bề mặt đỡ, người gõ, buổi thu và loại micro. Xác nhận nhãn sau khi mở trái hoặc theo quy tắc có căn cứ đã thống nhất.

Mẫu quạt, chạm dây, cọ vỏ, đặt trái xuống bàn và âm nền có thể thêm vào tập âm không phải tiếng gõ. Giữ các mẫu thiết bị hiện tại thành nhóm riêng. Không chia các đoạn cắt từ cùng bản ghi hoặc cùng trái qua cả train và validation.

## Thử nghiệm model tiếp theo

Giữ baseline Spatial8k + Legacy FP32 và frontend đã đối chiếu trên chip. Mỗi thí nghiệm cần so sánh cả âm sạch, nhiễu và độ bao phủ khi cho phép từ chối kết luận.

1. Huấn luyện tăng cường bằng nhiễu và đáp ứng tần số đo từ micro đã được xác minh. Nhiễu chỉ lấy từ tập train. Giới hạn biến đổi để không thay đổi nội dung nhãn độ chín.
2. Rà lại bộ lọc sự kiện với dữ liệu cọ, va chạm và chạm dây, bổ sung nhãn sự kiện thủ công để tránh coi mọi đỉnh trong tệp dừa là tiếng gõ đúng.
3. Đánh giá Spatial5k5 như bộ kiểm tra thứ ba. Phân tích hiện tại cho thấy lợi ích ở nhiễu nhưng có tổn thất trên âm sạch. Chưa thay thế model đang chạy.
4. Hiệu chuẩn điểm số và ngưỡng ở phần validation độc lập. Đánh giá theo trái và theo phiên 5–7 lần gõ, báo riêng tỷ lệ từ chối, sai trên tất cả lượt và sai trong lượt có kết luận cho từng lớp.
5. Khóa kiến trúc, biến đổi, ngưỡng và cách dừng trước khi mở tập kiểm mới theo buổi thu hoặc thiết bị.

Nếu cả ba model cần chạy, giải nén trọng số vào PSRAM và dùng một hàng đợi do CPU1 quản lý. Tổng bộ nhớ và thời gian phải đo trên chip trong lúc DMA và radio cùng hoạt động. Chấp nhận thời gian chờ sau khi gõ như người dùng đã chọn. Không giảm float32 sang int8 trong phương án này.

## Điều kiện xem xét triển khai

Ưu tiên số kết luận sai giảm mà không làm một lớp gần như luôn bị từ chối. So sánh với baseline trên cùng tập độc lập và báo khoảng bất định theo trái. Kết quả phát lại âm qua loa, kiểm thử native hoặc sai số số học nhỏ chỉ xác nhận đường xử lý. Chúng không thay thế đo trên tiếng gõ thật của micro ESP32.
