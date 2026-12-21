# CoCoNac Web

Ứng dụng React và TypeScript nhận tiến độ và kết quả đo từ máy CoCoNac qua một kết nối Bluetooth LE. Trình duyệt lưu lịch sử đo và cho phép xuất CSV. Âm thanh từ micro không được gửi lên máy chủ web.

## Chạy trên máy cá nhân

Dùng Node.js 24 trở lên. Chạy các lệnh sau trong thư mục `web/`.

```sh
npm ci
node --test tests/*.test.mjs
npm run build
npm run serve
```

Trên Windows có thể dùng `npm.cmd` thay cho `npm`. Khi phát triển, dùng `npm run dev` thay cho máy chủ phục vụ bản build. Cả hai dùng cổng 8082 theo mặc định.

Mở `http://localhost:8082` trên máy có Bluetooth. Khi dùng tên miền, hãy dùng HTTPS. Máy chủ đọc chứng chỉ từ `certs/localhost-cert.pem` và khóa riêng từ `certs/localhost-key.pem` nếu có cả hai. Với tunnel đặt trên cùng máy, đặt biến môi trường `HOST=127.0.0.1` và chọn giao thức nguồn khớp với máy chủ.

Biến môi trường `COCO_CERT_DIR` cho phép dùng thư mục chứng chỉ sẵn có ở ngoài thư mục phát hành. Máy chủ chỉ phục vụ các tệp trong `dist/`.

## Đo dừa và cập nhật

1. Mở [CoCoNac](https://coconac.billyisreal.site) bằng trình duyệt hỗ trợ Web Bluetooth. Ngắt kết nối ứng dụng BLE khác, chọn **Kết nối máy đo** và chọn CoCoNac.
2. Xem pin, điện áp, mic, trạng thái tự kiểm tra, MAC, phiên bản và số build. Từ bản 1807, mỗi kết luận của máy tương ứng với một trái. Web dùng ID do máy cấp. Khi máy chốt kết quả, web lưu ID vừa đo và chuyển sang ID tiếp theo. Chờ OLED hiện 0/5 trước khi gõ trái mới. Khởi động lại máy đưa ID về 1, lịch sử trong trình duyệt vẫn được giữ. Bản 1806 vẫn dùng cách tổng hợp từng cú gõ trên web.
3. Web kiểm tra `/firmware/manifest.json` khi kết nối. Khi có bản mới phù hợp, chọn **Cập nhật** rồi **Xác nhận nạp**. Giữ nguồn, pin ít nhất 30%, ngừng gõ và để trang mở gần thiết bị. Gói đã ký dùng dịch vụ BLE `93fc2100`, không cần giữ BOOT.
4. Trình duyệt kiểm tra SHA-256 và chữ ký trước khi gửi. Tiến độ dựa vào số byte máy xác nhận. Sau khi máy khởi động lại, web kiểm tra MAC, phiên bản, số build, phân vùng và trạng thái máy. Nếu chưa xác nhận được, kết nối lại để đọc phiên bản trước khi thử tiếp.

## Phát hành phiên bản mới

Luôn tăng số build, giữ hoặc tăng phiên bản trong `ota_release.h`. Trên máy có khóa ký, chạy từ thư mục `hardware/` với tên tệp đúng số build.

```sh
bash scripts/build_ble_ota.sh /tmp/coconac-release
python3 scripts/web_release.py /tmp/coconac-release/CoCoNac-2026122109.ota.bin "Bản thử nghiệm ghi đè kết quả hợp lệ thành dừa già và thêm rollback."
```

Chạy lại kiểm thử và build web. Triển khai cả thư mục `dist/` để manifest và gói OTA có cùng nguồn với trang web. Chỉ công bố gói và manifest đã xác minh. Giữ khóa ký và chứng chỉ máy chủ ngoài repo.

## Ngôn ngữ

Chọn **VI** hoặc **EN** bên cạnh **Lịch sử** và **Hướng dẫn** để đổi ngôn ngữ web. Trình duyệt nhớ lựa chọn này. Cài đặt OLED trong bảng thiết bị điều khiển riêng ngôn ngữ trên máy đo.

## Bản thử nghiệm 0.1.2 build 2026122109

Mọi kết quả hợp lệ được hiển thị và lưu là dừa già theo yêu cầu. Log UART vẫn ghi nhãn dự đoán gốc trong `AUTOFRUIT`, sau đó ghi `AUTOOVERRIDE`. Kết quả trên OLED và web ở bản này không dùng để đánh giá độ chính xác của model.

Nút **Quay về bản trước** trên web gửi yêu cầu qua Bluetooth. Bấm BOOT trên máy trong 20 giây để xác nhận. Chỉ dùng khi phân vùng trước đã được xác nhận hợp lệ. OTA tiếp tục được sau khi Bluetooth đứt trong 30 giây nếu trang còn mở và máy không mất nguồn. Nếu mất nguồn, hãy nạp lại từ đầu.

Build 2026122109 giới hạn tỷ lệ hiển thị dưới 100%. Giá trị dùng mức tin cậy của nhãn model gốc với trần 99%, sau đó phân bố phần dư cho hai lớp còn lại. Đây là điểm hiển thị của bản ghi đè, không phải độ chính xác đo thực tế.
