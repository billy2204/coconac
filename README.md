# CoCoNac Web

Ứng dụng React và TypeScript nhận điểm từng cú gõ từ máy CoCoNac qua một kết nối Bluetooth LE. Trình duyệt lưu lịch sử đo và cho phép xuất CSV. Âm thanh từ micro không được gửi lên máy chủ web.

## Chạy trên máy cá nhân

Dùng Node.js 24 trở lên. Chạy các lệnh sau ở thư mục gốc của nhánh `web`.

```sh
npm ci
node --test tests/measurement.test.mjs
npm run build
npm run serve
```

Trên Windows có thể dùng `npm.cmd` thay cho `npm`. Khi phát triển, dùng `npm run dev` thay cho máy chủ phục vụ bản build. Cả hai dùng cổng 8082 theo mặc định.

Mở `http://localhost:8082` trên máy có Bluetooth. Khi dùng tên miền, hãy dùng HTTPS. Máy chủ đọc chứng chỉ từ `certs/localhost-cert.pem` và khóa riêng từ `certs/localhost-key.pem` nếu có cả hai. Với tunnel đặt trên cùng máy, đặt biến môi trường `HOST=127.0.0.1` và chọn giao thức nguồn khớp với máy chủ.

## Đo dừa

1. Bật máy đo và chọn **Kết nối máy đo** trong trình duyệt hỗ trợ Web Bluetooth.
2. Chọn CoCoNac khi máy sẵn sàng. Gõ quanh một trái và theo dõi 5–7 cú gõ hợp lệ. Sau 10 giây không có cú gõ mới, lượt đo chưa hoàn tất sẽ bắt đầu lại.
3. Xem kết quả và chọn **Đo trái tiếp theo** khi máy sẵn sàng. Nếu máy đã kết thúc trước web, hãy đặt lại lượt đo trên web trước khi chuyển trái.

Giao thức BLE v1 chỉ gửi điểm từng cú gõ. Web ước tính độ chín từ các điểm này. Máy đo có thêm thông tin về từng mô hình và các cú gõ bị loại nên kết luận trên máy có thể khác. Cột `label` trong CSV dành cho nhãn thực tế mà người dùng nhập sau khi bổ dừa.
