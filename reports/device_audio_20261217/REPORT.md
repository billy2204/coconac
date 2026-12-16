# CoCoNac 0.1.1, kiểm chứng ngày 17/12/2026

Micro ESP32 có nhận âm thật. Phép đối chiếu theo thời gian cho thấy đỉnh đúng 1 kHz và 2,2 kHz xuất hiện trong khoảng phát âm, rồi trở về nền khi dừng. Đây là cập nhật cho nhận định trước đó khi chỉ nhìn tổng năng lượng và tỷ lệ phổ rộng. Tín hiệu thấp tần vẫn lớn, nên chưa suy ra độ nhạy hoặc chất lượng gõ thực tế từ phép thử này.

Bản đã nạp là **0.1.1 / build2026121702**. Tên BLE và model đều **CoCoNac**. Hai mạng Spatial8k và Legacy vẫn dùng trọng số float32 cũ, không có thay đổi trọng số hay chuyển sang int8. Cải tiến mới nằm ở kiểm tra chất lượng đầu vào, quản lý cache và đệm nghe.

[Trang nghe trên Mac](http://localhost:8792/) đang phục vụ âm thanh ESP32 qua Wi-Fi. Nguồn trực tiếp dùng PCM24/16 kHz, không gửi âm thanh qua BLE. Mục bản thu đối chiếu có ghi rõ lọc 80 Hz, tăng 35 dB và loại 250 ms đầu để tránh quá độ của bộ lọc. Nó là bản thu đã xử lý để nghe lại, không phải âm lượng gốc hoặc luồng trực tiếp.

ESP32 đã vào mạng Wi-Fi đã lưu do người dùng cho phép. IP lúc đo là [LAN IP], hostname coco-mic-78c8.local. Mac vẫn ở Wi-Fi nhà. Chỉ lấy khóa ký và cấu hình mạng đã được cho phép từ Windows. Build, ký, OTA, đo và phân tích thực hiện trên Mac. Mật khẩu mạng chỉ đi qua bộ nhớ và gói mã hóa, không lưu plaintext vào dự án hay log.

**Các tầng đã kiểm chứng**

GPIO42/40/41 → I2S Philips, 32-bit slot trái → DMA CPU0 → vòng PCM 30 giây trong PSRAM → phát hiện sự kiện và kiểm tra tín hiệu → log-mel 40×20 → cache tối đa 7 lần hợp lệ → Spatial8k CPU1 và Legacy worker CPU0 → quy tắc đồng thuận → OLED. Yêu cầu model và phiên gõ từ WebSocket được chuyển về CPU1, giữ một nơi sở hữu interpreter và cache.

| Phép kiểm | Kết quả | Phạm vi |
| --- | --- | --- |
| BCLK/WS đo bằng PCNT trên GPIO | Khoảng 1,023 MHz và 15,96 kHz | Cửa đo phần mềm ngắn, không phải đo dao động chính xác |
| Đường SD đổi kéo yếu lên/xuống | Bit đệm thay đổi, dữ liệu chính vẫn được điều khiển | Phù hợp một nguồn dữ liệu số đang hoạt động |
| Dịch bit và đảo cạnh clock | Không khôi phục được âm rõ | Đã trở về cấu hình trái 16 kHz ban đầu |
| Thử 16/32/48 kHz | Không có cải thiện đủ rõ | Chặn khởi động model 16 kHz khi mic còn ở tốc độ thử |
| Thu đệm 15 giây khi Wi-Fi tắt và dừng quảng bá BLE | Đủ 240.000 mẫu, 0 lỗi/tràn, mạng tự khôi phục | Không khẳng định toàn bộ phần cứng Bluetooth đã tắt |
| Vạch âm trong lượt thu đệm | Khoảng 8 dB trên dải lân cận ở 1 kHz, 13 dB ở 2,2 kHz | Prominence phổ trong cửa sổ, không phải SNR toàn dải hoặc SPL đã hiệu chuẩn |
| Hai model so với TFLite PC | 7/7 cùng nhãn, sai số điểm dưới 1e-4 | Vector xác minh, không phải 7 trái mới |
| Chạy trực tiếp qua mạng nhà | 3 phiên × 60 giây, 0 bỏ mẫu/lỗi đọc/tràn DMA | Có suy luận dồn và nối lại |
| Web nghe trong lúc 7 lượt suy luận | 0 nạp lại đệm, 0 gói bỏ phát, đệm khoảng 2 giây | Chromium mute kiểm lịch phát, không đo âm học ngoài loa |
| OTA production qua trình duyệt Chromium | Nạp build1702, khởi động app0 và từ chối gửi lại cùng phiên bản | Đã đi qua chọn tệp và nút gửi thật của trang; không mô phỏng upload bằng curl |
| Trang OTA trên Safari Mac | Tải đúng tên và 0.1.1 từ board | Không có phép cập nhật trực tiếp trên iPhone trong lượt này |
| Các lượt thu nền trên bản cuối | 10/10 không trả nhãn trái | 10 lượt báo mic_low_band và xóa cache, tất cả MORE sau đó bị từ chối |

RMS và phần năng lượng dưới 80 Hz vẫn cho thấy nền thấp tần lớn. Đỉnh phổ nhỏ nhưng trùng tần số và thời điểm mới là bằng chứng thu âm. Bố trí và khoảng cách mic–loa chưa được đo, nên chưa kết luận micro hỏng, độ nhạy kém bao nhiêu, hoặc toàn bộ nhiễu do Wi-Fi. Giảm công suất Wi-Fi và ngừng quảng bá BLE riêng lẻ chưa cho kết quả âm học ổn định. Chế độ thu đệm đã giúp nhìn rõ vạch âm, nhưng vẫn cần dữ liệu gõ thật để đánh giá ứng dụng.

**Lỗi phân loại nền đã phát hiện và xử lý**

Phát lại 10 đoạn nền ba giây qua đúng detector C++, hai model và chính sách cache cho 2 kết luận sai. Một ngưỡng thử nhẹ chỉ giảm còn 1. Vì vậy việc một lượt dài bị từ chối do too_many_taps không đủ chứng minh hệ thống sẽ từ chối mọi đoạn nền ngắn.

Ngưỡng cuối được cố định theo tỷ lệ năng lượng sai phân tại 80 Hz, bằng 4 sin²(π·80/16000) ≈ 0,000986879. Nó được áp vào cửa sổ PCM gốc trước khi chuẩn hóa đỉnh. Tín hiệu biến thiên quá chậm hoặc bị DC lấn át sẽ bị loại. Ngưỡng được chốt trước khi thu bản nền mới hai phút, có protocol và thời điểm kèm theo.

| Tập kiểm | Bản cũ | Ngưỡng mới |
| --- | --- | --- |
| 10 đoạn nền đã dùng để tìm lỗi | 2 đoạn trả nhãn | 0 |
| Bản nền mới hai phút, chia 40 đoạn | 3 đoạn trả nhãn | 0 |
| Sự kiện dừa đã qua bộ lọc cũ trong 327 bản ghi phát triển | 877 | 856 sau lọc cửa sổ |
| Sau điều kiện hủy capture có đa số ứng viên chất lượng thấp | 877 | 855 |

Theo lớp, số sự kiện giữ lại là 56/56 ở non, 255/260 ở chín vừa và 544/561 ở già. Việc loại thêm 22/877 sự kiện là đánh đổi ưu tiên giảm kết luận sai. Các sự kiện này là proxy theo nguồn bản ghi, chưa có nhãn gõ thủ công. Tỷ lệ giữ lại không phải độ chính xác độ chín. Các đoạn trong cùng bản thu nền có tương quan, không phải 40 thử nghiệm độc lập.

Nếu số ứng viên chất lượng thấp nhiều hơn số ứng viên còn lại trong capture, firmware trả mic_low_band, xóa toàn bộ cache trái hiện tại và yêu cầu bắt đầu lại. Điều này ngăn tích dần các cửa sổ nhiễu lẻ qua nhiều lần MORE. Bản native đã kiểm trường hợp này, giữ kết quả cuối trước khi xóa phiên và xóa kết quả cũ khi END đi qua mốc hết hạn của trái mới. Trên board thật, các yêu cầu MORE sau capture bị hủy đều bị từ chối với cache rỗng. OLED dùng trạng thái GÕ LẠI sẵn có khi bắt đầu hoặc khi lượt mới bị lỗi.

**Phạm vi kết quả**

Đã xác minh tín hiệu thu, đường truyền, các tầng xử lý, các nhánh lỗi và cải tiến loại nền trong điều kiện đã nêu. Đây là công việc kiểm tra tín hiệu khi người dùng chưa có trái để gõ. Chưa đo độ chính xác độ chín trên trái mới hoặc buổi thu độc lập, và không tuyên bố hệ thống không bao giờ có lỗi trong mọi môi trường.

Kết quả so sánh các kiến trúc và đề xuất bổ sung dữ liệu vẫn nằm trong [đề xuất cải thiện model](../device_audio_20261216/PROPOSAL.md). Các bước tiếp theo để đưa ra tuyên bố về độ chính xác cần dữ liệu đúng micro, nhiều trái non/chín vừa hơn và nhãn thật tách theo trái và buổi thu. Không dùng âm chuẩn hoặc bản nền để tạo nhãn độ chín.

Các JSON kèm theo, source commit và firmware manifest là bằng chứng kiểm tra. Mẫu thu và khóa nằm riêng ngoài Git tại thư mục kiểm thử trên Mac. Bộ lọc cửa sổ được đối chiếu native với prototype trên 337 clip, không có khác biệt về số sự kiện hoặc quyết định lọc.

**Trạng thái máy chủ Mac**

Bridge ghi nhớ địa chỉ IPv4 nội bộ từ thông tin đã xác thực đúng chip, thử IP trước mDNS và xác thực lại ở mỗi kết nối. Điều này tránh phụ thuộc vào mDNS không ổn định trên router. Cache chỉ chứa địa chỉ thiết bị, không có khóa. Host và Origin localhost vẫn được kiểm tra, tag GCM sai bị từ chối trước khi phát.

17 kiểm thử native/chữ ký/serial và bài tích hợp loopback đều đạt. Cấu hình microphone khi kết thúc là kênh trái 16 kHz, GPIO42/40/41, Wi-Fi và quảng bá BLE đã khôi phục. Giới hạn Safari Mac là chỉ kiểm trang tải và phiên bản. Tự động hóa JavaScript Safari và Accessibility của hệ thống không được bật, nên chưa xác minh thao tác chọn tệp/gửi OTA bằng Safari hoặc iPhone; phép cập nhật qua trang thật chạy bằng Chromium.

Bridge Mac đang chạy bằng tiến trình tách khỏi phiên lệnh hiện tại và đã kiểm nghe lại sau khi lệnh khởi động kết thúc. Chưa cài tự khởi động sau reboot Mac. Thử LaunchAgent không tới được board dù server localhost vẫn hoạt động; cấu hình thử đã được gỡ, không coi nó là service hoạt động. Dùng lại lệnh chạy bridge trong NRF_MONITOR.md khi cần khởi động lại.
