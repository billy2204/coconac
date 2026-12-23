export type Locale = "vi" | "en";
export const LOCALE_KEY = "coconac_web_language";
const english: Record<string, string> = {
  "Chế độ thử nghiệm. Mọi kết quả hợp lệ được hiển thị và lưu là dừa già. Kết quả này không phản ánh nhãn gốc của model.": "Test mode. Every valid result is shown and saved as mature. This does not reflect the model's original prediction.",
  "Nhấn nút BOOT trên máy trong 20 giây sau khi gửi yêu cầu.": "Press BOOT on the device within 20 seconds after sending the request.",
  "Quay về firmware trước đã được xác nhận.": "Return to the previously verified firmware.",
  "Xác nhận quay về": "Confirm rollback",
  "Quay về bản trước": "Roll back",
  "Nhấn BOOT trên máy để quay về bản trước.": "Press BOOT on the device to roll back.",
  "Dừa non": "Young",
  "Dừa vừa": "Mid-stage",
  "Dừa già": "Mature",
  "Chưa già": "Not yet mature",
  "Chưa rõ": "Inconclusive",
  "Kết quả từ máy": "Device result",
  "Giống dừa": "Variety",
  "Chưa chọn": "Select",
  "Môi trường": "Environment",
  "Ngoài vườn": "Outdoors",
  "Trong nhà": "Indoors",
  "Sau khi bổ": "After opening",
  Non: "Young",
  Vừa: "Mid-stage",
  Già: "Mature",
  "Chưa có lượt đo nào": "No measurements yet",
  "Đang tìm máy": "Looking for device",
  "Chưa kết nối": "Disconnected",
  "Gõ lại": "Tap again",
  "Sẵn sàng đo": "Ready to measure",
  "Chờ dữ liệu": "Waiting for data",
  "Cần gõ thêm": "More taps needed",
  "Đang đo…": "Measuring…",
  "Kết quả do máy đo xác nhận. Chờ 3 giây trước khi đổi trái.":
    "The device confirmed this result. Wait 3 seconds before switching coconuts.",
  "Máy chưa đủ dữ liệu. Hãy gõ lại trên cùng một trái.":
    "The device needs more data. Tap the same coconut again.",
  "Gõ thêm từng cú, chờ kết quả trên máy.":
    "Tap once at a time and wait for the result on the device.",
  "Gõ đều quanh cùng một trái dừa.": "Tap evenly around the same coconut.",
  "Các cú gõ chưa đồng nhất. Hãy đo lại.": "The taps gave inconsistent results. Try again.",
  "Gõ thêm từng cú, tối đa 7 cú cho trái này.":
    "Keep tapping one at a time, up to 7 taps per coconut.",
  "Đặt máy sát vỏ dừa và gõ đều quanh trái.":
    "Hold the device near the shell and tap evenly around the coconut.",
  "Kết nối máy đo để bắt đầu.": "Connect the device to get started.",
  "Lịch sử": "History",
  "Hướng dẫn": "Guide",
  "Đo độ chín dừa": "Coconut maturity",
  "Tiến độ cập nhật": "Update progress",
  "Máy đo chưa vượt qua bước tự kiểm tra. Hãy kiểm tra lại thiết bị.":
    "The self-test failed. Check your device.",
  "Ngắt kết nối": "Disconnect",
  "Đang cập nhật máy đo": "Updating device",
  "Đang tìm máy…": "Looking for device…",
  "Kết nối máy đo": "Connect device",
  "Chờ đo trái tiếp theo": "Waiting for the next coconut",
  "Chờ gõ lại": "Waiting for another tap",
  "Đang nhận cú gõ": "Recording taps",
  "Đang chờ cú gõ": "Waiting for taps",
  "Đo trái tiếp theo": "Next coconut",
  "Đo lại": "Try again",
  "Đo lại từ đầu": "Start over",
  "Kết quả đo": "Result",
  "Trong phiên": "This session only",
  "Đã lưu": "Saved",
  "Cú gõ hợp lệ": "Valid taps",
  "Điểm trung bình trên web có thể khác kết luận của máy đo.":
    "The web average may differ from the device result.",
  "Lần đo gần đây": "Recent measurements",
  "Xem tất cả": "View all",
  "Không lưu được trên trình duyệt này. Hãy xuất CSV trước khi đóng trang.":
    "This browser could not save your history. Export a CSV before closing the page.",
  "Cách đo dừa": "How to measure",
  "Xóa lịch sử đo?": "Clear measurement history?",
  "Lịch sử đo": "Measurement history",
  Đóng: "Close",
  "Bật máy CoCoNac và Bluetooth. Nhấn": "Turn on CoCoNac and Bluetooth. Select",
  "rồi chọn CoCoNac.": "and choose CoCoNac.",
  "Giữ máy cách vỏ khoảng 3–5 cm. Gõ 5 lần quanh cùng một trái, cách nhau khoảng 1 giây. Nếu cần, gõ thêm tối đa 2 lần.":
    "Hold the device 3 to 5 cm from the shell. Tap around the same coconut 5 times, about a second apart. Add up to 2 more taps if needed.",
  "Chờ kết quả trên máy. Với bản 0.1.1, 0.1.2 và 0.1.3, máy tự chuyển lượt sau khi chốt kết quả. Nếu bản cũ hiện nút Đo trái tiếp theo, hãy nhấn nút đó.":
    "Wait for the result on the device. Versions 0.1.1, 0.1.2, and 0.1.3 start a new measurement automatically after confirming. On older versions, select Next coconut if prompted.",
  "Máy gửi tiến độ và kết quả từng trái qua Bluetooth. Với firmware cũ chỉ gửi từng cú, web sẽ ước tính kết quả. Khi cập nhật, không gõ và giữ trang mở.":
    "The device sends progress and results over Bluetooth. With older firmware that sends individual taps, the website estimates the result. During updates, stop tapping and keep this page open.",
  "Lưu trên trình duyệt này. Chọn một lượt đo để xem chi tiết.":
    "Measurements are stored in this browser. Select one to see the details.",
  "Xuất CSV bản cũ": "Export previous CSV",
  "Dữ liệu cũ có thể gồm lượt đo thử.": "Older records may include demo measurements.",
  "Xóa lịch sử": "Clear history",
  "Xuất CSV": "Export CSV",
  Hủy: "Cancel",
  "Xóa tất cả": "Delete all",
  "Kiểm tra điện áp": "Check voltage",
  "Chưa đọc được pin": "Battery unavailable",
  "Máy chưa hoàn tất tự kiểm tra.": "The device has not finished its self-test.",
  "Kiểm tra nguồn và sạc đến ít nhất 30%.": "Check the power supply and charge to at least 30%.",
  "Chờ máy đo xong.": "Wait for the measurement to finish.",
  "Máy đo": "Device",
  "Máy đo độ chín dừa": "Coconut maturity meter",
  Pin: "Battery",
  "Chưa đọc được": "Unavailable",
  "MAC máy đo": "Device MAC",
  "Chưa có trạng thái": "Status unavailable",
  "Tự kiểm tra đạt": "Self-test passed",
  "Cần kiểm tra máy": "Check device",
  "Ngôn ngữ": "Language",
  "Song ngữ": "Bilingual",
  "Tự chuyển ID sau kết quả hợp lệ. Gõ lại vẫn giữ cùng ID.":
    "After a valid result, the device moves to the next ID. Retries keep the same ID.",
  "Có bản mới": "Update available",
  "Giữ máy bật, ngừng gõ và giữ trang này mở cho tới khi máy khởi động lại.":
    "Keep the device on, stop tapping and leave this page open until the device restarts.",
  "Đang kiểm tra bản mới…": "Checking for updates…",
  "Không tải được thông tin cập nhật.": "Could not load update information.",
  "Máy chưa hỗ trợ cập nhật qua web.": "This device does not support web updates.",
  "Đang dùng phiên bản mới nhất.": "Your firmware is up to date.",
  "Không có bản cập nhật phù hợp.": "No compatible update available.",
  "Để sau": "Later",
  "Xác nhận nạp": "Confirm update",
  "Cập nhật": "Update",
  "Kiểm tra lại": "Check again",
  "Chỉ đổi phiên bản. Giữ nguyên mô hình và cách nhận diện.":
    "Only the version number changes. The models and detection settings stay the same.",
  "Nhiều nước, cơm mỏng": "Plenty of water and a thin layer of flesh",
  "Cơm dày hơn, thích hợp ăn tươi": "Thicker flesh, good for eating fresh",
  "Cơm cứng, thích hợp nạo hoặc ép dầu": "Firm flesh, good for grating or pressing for oil",
  "Chưa nghe rõ tiếng gõ — đặt máy sát vỏ dừa 3–5 cm rồi gõ lại":
    "The tap was unclear. Hold the device 3 to 5 cm from the shell and tap again.",
  "Tiếng gõ hơi nhỏ — giữ máy sát vỏ dừa và gõ lại":
    "The tap was too quiet. Move closer to the shell and tap again.",
  "Âm thanh bị rè hoặc quá lớn — thử gõ lại ở chỗ ít ồn hơn":
    "The sound was distorted or too loud. Try again somewhere quieter.",
  "Đang tải và xác minh firmware…": "Downloading and verifying firmware…",
  "Đã truyền đủ. Đang kiểm tra máy sau khởi động…":
    "Transfer complete. Checking the device after restart…",
  "Cập nhật bị gián đoạn. Kết nối lại để kiểm tra.":
    "Update interrupted. Reconnect to check the device.",
  "Đã quá 10 giây giữa hai cú gõ. Hãy gõ lại từ đầu.":
    "More than 10 seconds passed between taps. Start again.",
  "Trình duyệt này chưa hỗ trợ Web Bluetooth. Hãy dùng Chrome hoặc Edge trên máy tính hay Chrome trên Android.":
    "This browser does not support Web Bluetooth. Try Chrome or Edge on desktop or Chrome on Android.",
  "Đã mất kết nối. Đưa máy đo lại gần rồi kết nối lại.":
    "Connection lost. Move the device closer and reconnect.",
  "Gói dữ liệu không hợp lệ. Hãy gõ lại.": "Invalid data packet. Tap again.",
  "Chưa chọn máy đo. Bật Bluetooth và chọn CoCoNac trong danh sách.":
    "No device selected. Turn on Bluetooth and select CoCoNac from the list.",
  "Không thể kết nối. Kiểm tra nguồn máy đo và ngắt kết nối Bluetooth ở thiết bị khác.":
    "Could not connect. Check that the meter is on and disconnect it from other Bluetooth devices.",
  "Không thể đổi ngôn ngữ OLED.": "Could not change the OLED language.",
  "Mất kết nối Bluetooth.": "Bluetooth connection lost.",
  "Bản cập nhật không phù hợp với máy.": "This update is incompatible with the device.",
  "Kiểm tra nguồn và sạc pin đến ít nhất 30% trước khi cập nhật.":
    "Check the power supply and charge to at least 30% before updating.",
  "Đang đo hoặc mất kết nối. Hãy thử lại khi máy sẵn sàng.":
    "The device is measuring or disconnected. Try again when it is ready.",
  "Chưa xác nhận khởi động lại. Kết nối lại để kiểm tra.":
    "Restart unconfirmed. Reconnect to check.",
  "Chưa xác nhận phiên bản mới. Kết nối lại để kiểm tra.":
    "New firmware unconfirmed. Reconnect to check.",
  "Không thể đổi ngôn ngữ.": "Could not change the language.",
  "Phiên bản không hợp lệ.": "Invalid version.",
  "Thông tin bản cập nhật không hợp lệ.": "Invalid update information.",
  "Không tải được danh sách cập nhật.": "Could not load the update list.",
  "Chữ ký không hợp lệ.": "Invalid signature.",
  "Gói tải về sai kích thước hoặc SHA-256.":
    "The download size or SHA-256 checksum does not match.",
  "Gói không khớp firmware ESP32-S3.": "The package does not match the ESP32-S3 firmware.",
  "Chữ ký firmware không hợp lệ.": "Invalid firmware signature.",
  "Phiên bản không khớp gói cập nhật.": "The version does not match the update package.",
  "Không tải được firmware.": "Could not download firmware.",
  "Trạng thái OTA không hợp lệ.": "Invalid OTA status.",
  "Thiết bị hoặc phiên bản đã thay đổi.": "The device or version has changed.",
  "Máy đang bận hoặc đã có phiên bản mới hơn.":
    "The device is busy or already has a newer version.",
  "Máy chưa xác nhận chữ ký.": "The device has not confirmed the signature.",
  "Đang đo dừa. Hãy chờ hết lượt.": "Wait for the current measurement to finish.",
  "Máy không xác nhận dữ liệu.": "The device did not acknowledge the data.",
  "Máy báo lỗi ghi firmware": "Firmware write error",
  "Máy từ chối gói cập nhật": "Update rejected by the device",
  "Máy dừng nhận firmware": "Firmware transfer stopped",
};

export function translate(locale: Locale, text: string) {
  if (locale === "vi") return text;
  if (Object.prototype.hasOwnProperty.call(english, text)) return english[text];
  // The firmware transfer includes a numeric device error code.
  const code = text.match(/^(.+)( \(\d+\)\.)$/);
  if (code && Object.prototype.hasOwnProperty.call(english, code[1]))
    return english[code[1]] + code[2];
  return text;
}
