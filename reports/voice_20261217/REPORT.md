# Kiểm tra giọng nói trên CoCoNac ngày 17/12/2026

**Kết quả nghe lời nói trên ESP32 chưa đạt.** Đã thu đồng thời bằng hai mic trong hai lượt có báo trước cho người dùng, không phát tín hiệu trong những lượt đó. Đã phát riêng từng bản trên loa Mac bằng afplay. Mic Mac có lời nói theo bộ nhận dạng tiếng Việt cục bộ. Không xác nhận được người nói, nội dung hay khoảng cách tới mic. Từ bản ESP32 không nhận ra lời nói đáng tin cậy. Nhận dạng tự động có thể tạo chữ từ nhiễu.

[Trang nghe trên Mac](http://localhost:8792/) có nút thu ESP32 15 giây rồi phát lại. Chọn **Giảm nhiễu khi thu**, bấm thu, chờ đếm ngược rồi nói khi trang báo đang thu. Board tạm tắt Wi-Fi và dừng quảng bá BLE, ghi trong PSRAM, tự nối lại mạng và gửi bản ghi đã kiểm tra tính liên tục. Lúc nhận dữ liệu xong, web tự phát, có thể tăng dần mức nghe. Việc dừng trên Mac không ngắt được khoảng ghi 15 giây đã hẹn trên chip. Board có thể giữ bản thu trong RAM cho đến khi ghi đè hoặc khởi động lại. Bản âm thử cũ trong danh sách được ghi rõ để tránh nhầm với tiếng môi trường.

## Đo trên thiết bị

- CoCoNac 0.1.1, OTA ký trên Mac từ build 2026121702 sang 2026121703, app1. Đã kiểm tra board tự về mạng nhà sau nhiều lượt. Không thay pinout hay trọng số FP32.
- Trước cập nhật, thu bình thường đủ 240.000 mẫu ESP32, 0 đứt. Mic Mac qua FFmpeg chỉ có 12,65 giây. Lượt sau dùng Core Audio trên Mac đủ 16 giây bao quanh cửa ghi giảm nhiễu 15 giây của ESP32. Hai file phát lại có lọc trầm, tăng mức riêng để dễ nghe. Không trộn nguồn và không chèn tiếng thử vào bản người dùng. File âm thanh và nội dung nhận dạng để riêng trên Mac ngoài Git.
- Một tệp nghe mẫu cũ có 440, 1.000 và 2.200 Hz. Bên cạnh đó, ngay trong PCM trước web có nhiễu lặp khoảng 102,4 ms khi truyền trực tiếp. Chưa thể quy mọi tiếng bíp cho cùng một nguyên nhân.
- Đối chứng riêng bằng cùng một câu đọc tổng hợp tiếng Việt từ loa Mac trong cả hai chế độ trên cùng build mới. Ở đoạn nền trước câu đọc, mức RMS 150–3.500 Hz giảm từ khoảng −58,5 xuống −81,2 dBFS. Tự tương quan ở độ trễ 1.639 mẫu trên dải này sau khi bỏ 0,5 giây đầu giảm từ 0,384 xuống gần 0. Mức trong lúc đọc ở chế độ giảm nhiễu chỉ cao hơn nền ban đầu khoảng 0,3 dB. Không diễn giải mức giảm nhiễu thành mức tăng SNR hoặc độ rõ lời nói. Không tách riêng được ảnh hưởng của Wi-Fi, quảng bá BLE, nguồn và vị trí mic.
- Kiểm tra chéo hai mic ở lượt giảm nhiễu bằng cách tìm độ trễ gần một giây từ sáu giây đầu sau khi bỏ nửa giây khởi động, kiểm lại độ trễ đó trên phần còn lại. Không dải nào trong ba dải vượt phân vị 99 của các độ trễ đối chiếu ở nửa sau. Đây là kiểm tra thăm dò, chưa thể xác nhận cùng lời nói trên hai kênh.
- Lượt tải 300 giây trước OTA có một lần nhảy vị trí mẫu, 0 tràn DMA. Script đã dừng tại kiểm tra này nên các bước tiếp theo trong script không được tính đạt. Thử dồn gói theo đợt cũng đứt một lần mỗi lượt. Chế độ giảm nhiễu dùng bộ nhớ trên chip, kiểm số thứ tự từng gói và bộ đếm lỗi trước khi phát.
- Chromium tắt tiếng đã chạy trọn đường thu giảm nhiễu trên board thật, nhận đủ 240.000 mẫu và phát lại đến hết. Phép thử này kiểm luồng trình duyệt. Kiểm tra phát thật trên Mac dùng afplay riêng. Chưa xác minh giao diện mới trên Safari. Bộ kiểm thử dự án chạy với cache tạm và cryptography từ môi trường monitor, 42 đạt và 18 cảnh báo thư viện. Kiểm thử Web Audio, mô phỏng hủy/mất mẫu và kiểm tra loopback chạy riêng.

Chi tiết trong [số đo](checks.json) và [đối chiếu hai mic](voice-check.json). Chưa đo VDD tại module hoặc xác minh tụ. Nếu cần phân biệt lỗi module và mạch, nên so với một mic khác cùng vị trí, cùng nguồn và cùng mức âm trước khi kết luận.

[Kiểm tra sau khi nối lại Wi-Fi](after.json) thu đủ 400.000 mẫu trong lượt 25 giây, không ngắt, không lỗi đọc, không tràn DMA. Cả hai mạng giữ nguyên nhãn trên 7 vector đối chiếu.
