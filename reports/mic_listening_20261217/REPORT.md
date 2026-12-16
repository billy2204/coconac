# CoCoNac, cải thiện phần nghe micro

Người dùng xác nhận dây micro dài 5 cm. Chưa có bằng chứng quy nguyên nhân nhiễu cho chiều dài dây. Mic có đáp ứng âm học nhưng nền DC/thấp tần lớn như báo cáo kiểm chứng trước đó.

Đã triển khai lọc high-pass Butterworth bậc 4 ở 80 Hz cho phần nghe trực tiếp và nghe lại trên localhost:8792. Hai tầng biquad dùng Q tuyến tính 0,5411961001 và 1,3065629649, đổi sang dB theo Web Audio. Nút Tắt và lựa chọn 350 Hz vẫn hoạt động. Mức khuếch đại mặc định vẫn 0 dB, người nghe tự tăng âm bằng thanh trượt.

Thay đổi này chạy ở trình duyệt Mac. Firmware vẫn 0.1.1/build2026121702; PCM gốc, vòng DMA, bộ kiểm tra chất lượng và đầu vào hai model FP32 giữ nguyên. Không thực hiện OTA mới và không tuyên bố đã sửa phần cứng hoặc tăng độ chính xác độ chín.

## Số đo

| Phép đo | Bản trước | Bản mới |
| --- | --- | --- |
| Đáp ứng 20 Hz của graph Web Audio thật, so với bypass cùng graph | −24,10 dB | −48,17 dB |
| Ảnh hưởng ở 1 kHz, so với bypass | Gần 0 dB | Gần 0 dB |
| Năng lượng dưới 40 Hz trên bản quiet-esp.npy | Mốc so sánh | Giảm thêm 18,43 dB |

So sánh bản thu dùng scipy Butterworth 80 Hz bậc 2/bậc 4, bỏ giây đầu để tránh quá độ. Nó gần tương ứng bộ lọc cũ Q=-3 dB. Dải quanh 440 Hz, 1 kHz và 2,2 kHz thay đổi dưới 0,005 dB trên chính bản thu đó. Đây là phép phân tích kỹ thuật trên bản thu đã dùng, không phải kiểm định độc lập. Không diễn giải thành SNR tổng thể hoặc độ nhạy micro được cải thiện tương ứng. Nhiễu nằm cùng dải tiếng gõ vẫn còn; lọc mạnh hơn hoặc tăng âm không khôi phục được tín hiệu đã mất.

Kiểm thử render graph production với hai âm 20 Hz và 1 kHz đã thất bại trước sửa và qua sau sửa. Dùng bypass để loại ảnh hưởng makeup gain của DynamicsCompressor. Bài này kiểm cả nối hai tầng, độ suy giảm, giữ dải thông và điều khiển Tắt. Web nghe trực tiếp và phát lại cũng qua trên Chromium, 25 gói đầu không ngắt/tràn DMA/lỗi đọc. Không có kiểm nghe chủ quan của người dùng hoặc kiểm phát âm Safari trong lượt này.

42 kiểm thử dự án qua, với 18 cảnh báo thư viện TensorFlow/TFLite và sklearn. Lệnh pytest ban đầu không thu thập được tests/test_ota_sign.py vì môi trường ML thiếu cryptography, và tests/test_robust_research.py vì đường cache WSL được ghi cứng. Đã chạy lại toàn bộ 42 test bằng môi trường ML, bổ sung site-packages của runtime monitor vào cuối sys.path và gán CACHE của prepare_robust_audio vào thư mục tạm trước khi import research. Không sửa source nghiên cứu hoặc tạo đường /home/billy trên Mac. Đây là điều chỉnh môi trường kiểm thử; pytest mặc định vẫn cần cấu hình môi trường phù hợp. Kiểm thử Web Audio là lệnh riêng `python tests/check_monitor_filter.py`, cần Playwright Chromium.

## Phần cứng cần kiểm tiếp

- Kiểm tra tiếp xúc VDD/GND và mức 3,3 V ngay tại module. Số đo pin 2S không xác minh được chất lượng nguồn mic. Đồng hồ đo DC cũng không loại trừ nhiễu nguồn nhanh.
- Kiểm tra module đã có tụ bypass 100 nF đặt gần mic chưa. Datasheet khuyến nghị tụ gốm X7R hoặc tốt hơn giữa VDD và GND, đường nối ngắn. Chỉ bổ sung nếu thiếu hoặc vị trí không phù hợp; chưa xác minh module thật có thiếu tụ hay không.
- Giữ lỗ thu đáy thông thoáng, tránh áp sát bàn hoặc bị vỏ che. Thử vị trí tách rung cơ học để phân biệt tiếng ù do rung và nhiễu điện.
- Nếu các bước đó vẫn không giảm nhiễu, đối chiếu một module mic đã biết hoạt động tốt trong cùng bố trí trước khi kết luận hỏng mic. Chưa có phép thử thay module.

Nguồn kỹ thuật là [datasheet INMP441, trang 15](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/inmp441.pdf) và [quy ước Q của Web Audio](https://www.w3.org/TR/webaudio-1.1/). Raw audio và khóa vẫn ở thư mục riêng ngoài Git.

## Kiểm tra khi chạy pin

Sau khi người dùng xác nhận đang chạy pin, đã thu thêm 5 giây trên đúng chip, 80.000 mẫu 16 kHz, không mất mẫu/lỗi đọc/tràn DMA. Phân tích Welch sau khi bỏ 0,5 giây đầu cho thấy khoảng 97,1% năng lượng PSD dưới 80 Hz. Nhiễu thấp tần vẫn hiện diện ở trạng thái chạy pin. Đây không phải thử nghiệm A/B nguồn có kiểm soát; vị trí, âm nền và VDD chưa được đo, nên chưa xác định nguyên nhân là ổn áp, rung cơ học hay module mic. Không dùng phép đo này để quy lỗi cho USB hoặc khẳng định nguồn 3,3 V sạch.
