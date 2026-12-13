# CoCo — Antigravity takeover, 14/12/2026

Đã train/xuất model float32, lấy backup đủ16MiB, nạp firmware và xác minh model
khởi động trên board thật. **Chưa hoàn tất HIL**: reset USB đã sửa; lượt tiếp theo
boot tốt nhưng gói feature đầu tiên trả CRC/timeout. Bản sửa USB có ACK đã build,
31 pytest đạt, chưa nạp lại vì quy tắc dừng sau hai lỗi trong prompt người dùng.
Đã gửi yêu cầu cho phép retry và tự sửa lỗi phần mềm HIL đến khi hoàn tất.

## Sáu bước kế thừa

| Bước | Trạng thái và bằng chứng |
|---|---|
|1 Backup/fetch data|Đạt. Backup mới đủ16,777,216bytes bằng esptool5.3 ROM `--no-stub`, không còn lỗi dừng4096bytes. Dataset canonical sẵn có.|
|2 So sánh model|Đạt.5 cấu hình float32×3 outer folds; epoch từ inner validation; CAL040/041 trùng được gộp; train/val/test không chia chéo group/hash.|
|3 Pipeline/export|Đạt, đổi int8 của Antigravity sang float32 theo yêu cầu người dùng. Spatial8k refit4epochs/seed42, xuất88384bytes; zlib lossless79287bytes.|
|4 Build firmware|Đạt compile/link với model thật, ESP-DSP FFT và sparse mel float32. Bản sửa USB mới695376bytes, chưa nạp.|
|5 Flash/hardware|Đã nạp bản F32 trước sửa USB, SHA model khớp, runtime đúng16MB/8MB/240MHz. Replay54 recording/156event, ma trận6ô và3reset chưa hoàn tất.|
|6 Test/report|31 pytest đạt; C++327 recording/948event và state/cache tests đạt. Báo cáo HIL cuối chờ bước5.|

## Model so với full model

Ứng viên Spatial8k:21171tham số,40×20log-mel,16kHz,FFT512/Hann400/hop160,
Slaney80–8000Hz,log(x+1e-6). Front-end causal-multi-event-v3 được mô tả ởREADME
firmware; đây là đổi kiến trúc/front-end, không được gọi là chỉ nén baseline cũ.

- F32 gốc88384bytes; packed79287bytes (giảm10.29%). Giải nén đúng từng byte/SHA256.
- Keras GPU float32 so với TFLite score lệch tối đa7.15e-7, không đổi nhãn.
- Không có tensor int8/uint8/int16; PCM16/CRC/index thuộc vận chuyển dữ liệu.
- Model SHA256: `24655c7e088bb3d4a420255a1b98ae7324bacd4315918c9a95ba896fdaf1ae31`.

Trên18 trái test cũ: **14/18, macroF1=0.682222**, ngang baseline full cũ90428bytes.
Mature chỉ2/5; premature1/1, overmature11/12. Ma trận theo hàng nhãn thật:
`[[1,0,0],[1,2,2],[0,1,11]]`. Gộp mọi event theo recording/trái và lấy event đầu
cho cùng số trái đúng; cross entropy lần lượt0.5320/0.5701. Chưa có bằng chứng
chính xác hơn baseline hoặc robust với micro đích. Wilson95% cho14/18 là54.8–91.0%;
cho2/5 là11.8–76.9%. Bộ18 trái đã bị dùng lại ở nghiên cứu trước, không độc lập mới.

Selection và epochs đã khóa trước khi mở test trong lượt này. Không chọn lại theo
test. Lệnh export từ chối chạy lại ngay từ đầu nếu historical marker tồn tại, đã
kiểm artifact không đổi khi bị từ chối. Baseline/artifacts/web giữ nguyên.

| Candidate | Mean clean fruit macroF1 |15dB stress macroF1 |0.7clean+0.3stress | Epochs |
|---|---:|---:|---:|---:|
|Spatial8k|0.768398|0.721616|0.754363|4|
|Spatial5k5|0.714745|0.787846|0.736676|7|
|DS8k|0.685413|0.720641|0.695982|11|
|Hybrid8k|0.668294|0.660150|0.665851|18|
|Hybrid5k5|0.620411|0.637978|0.625681|7|

Stress thêm ESC50 sau khi cắt event, không chứng minh onset trong tiếng ồn phòng.
Data chỉ127 trái, mất cân bằng mạnh. Nhiều event/recording không tạo thêm trái độc
lập. CV trước của Antigravity có duplicate chéo fold và holdout dùng để so nhiều
kiến trúc; kết quả15/18 trước không phải xác nhận độc lập của model chọn.

## Backup và trạng thái board thật

Backup Windows `C:\Users\Billy\CoCo-hardware-backups\esp32s3-com5-before-resume-20261214.bin`,
16,777,216bytes, SHA256
`adcfc6a51f33398c57669923d6618495f04325aa10400186e27f288e7b89222a`.
Đã chép sang `Documents/CoCo-hardware-backups/` trên Mac và đối chiếu cùng SHA.
ROM đọc mất1142s; source esptool đọc từng64bytes. Hai lỗi stub trước giữ trong log.

Đúng ESP32-S3 QFN56 rev0.2, MACa4:cb:8f:e4:78:c8, COM5. Trước nạp, bảnghuge_app
chỉ dùng4MiB đầu: app0=3MiB, SPIFFS896KiB. Bảng mới: app0/app1 mỗi4MiB,
PCM8,257,536bytes và coredump64KiB, kết thúc đúng16MiB. NVS giữ nguyên.

Runtime đã đo (một boot thành công, chưa phải3 lần HIL đạt):

|Mục|Kết quả|
|---|---|
|Flash/PSRAM/CPU|16,777,216 /8,388,608bytes /240MHz|
|Flash mode|enum0=QIO; bootloader DIO header theoArduino generated flash_args|
|PSRAM mode|active qio_opi sdkconfig.h: OCT,80MHz (build/sdkconfig generic QUAD không phải header đang dùng)|
|App partition/headroom|4,194,304 /3,499,120bytes|
|App đang nạp|695184bytes, SHA `f397a5b9065ae3bc736a4b64885f7cec871390366f2f044fd1b4703e27b1d195`|
|Tensor arena|PSRAM66352bytes thực dùng,131072bytes reserve; flash/internal init66348bytes|
|Heap sau boot mặc định|RAM nội339196bytes,PSRAM7791700bytes|
|Stack high water|6188, theoAPI Arduino/FreeRTOS; không suy là stack dùng toàn bộ|
|Battery/micro|unknown /unconfigured|

Heap/mode sẽ đổi khi tăng USB buffer ở bản sửa, nên đây không phải budget bản mới.
Chưa có Invoke timing hay label parity trên board: FEAT đầu thất bại ở vận chuyển,
không được thay bằng số đo PC hoặc timing int8 trước của Antigravity.

## Bản sửa USB sẵn sàng để nạp

- HWCDC RX/TX8192bytes; SDK mặc định256bytes.
- Host gửi tối đa512bytes, chờ `ACK n` cumulative trước khối tiếp theo. CRC32 vẫn
  kiểm toàn payload; ACK là flow control, không thay CRC hay ngưỡng score1e-4.
- Log lỗi thêm số byte nhận/CRC thực để phân biệt mất gói và sai checksum.
- Reset host nhảDTR trướcRTS; một boot sau sửa reset đã xác minhSPI_FAST_FLASH_BOOT.
- App mới695376bytes, SHA256
  `7c55cc0413185297cf9d7074ee81e5f2f0411cedf0eb72c2e20e1b5a6f57cd82`.
- Artifact trong `artifacts/antigravity_resume/esp32/` là **bản mới chưa nạp**;
  `flash_20261214.json` mô tả bản cũ đang nạp. Không nhầm hai hash.

## Các kiểm tra đã đạt ngoài chip

C++ trên Windows/WSL:327 WAV development/948event có onset và waveform bit-exact
với Python; feature maxerror0.000106812; score qua cùng TFLite maxerror0.00000190735,
không đổi nhãn. Đây không phải đo ESP32. Kiểm null/NaN/silence và C++ cache state
(ownership, duplicate, mixed fruit, overflow, reset, resume5→7, abstain) đạt.
31 pytest gồm framing nhị phân có byte xuống dòng, CRC sai, payload ngắn, NaN,
score delta nhỏ nhưng class đổi, cumulative ACK đúng/sai. `pytest_summary.json`
và `raw_log_manifest.json` ghi hash log.

## Những bước còn lại sau chấp thuận

1. Giữ log hai lỗi, chuyển `hil-reset1` lỗi sang tên khác; nạp bản ACK đã build bằng
   `scripts/flash_resume_windows.py` (tự kiểm backup/hash/MAC/partition trước ghi).
2. Native Windows Python chạy `verify_resume_hil.py --port COM5 --fixtures
   hil_fixtures.json.gz --output hil-reset1 --reset`. Model/float tolerance giữ nguyên.
3. Nếu đạt: chạy reset2 với `--queue-before-reset` để kiểm bỏ phiên dang dở; reset3
   độc lập. Mỗi lượt replay54 recording/156event, sáu memory placement×30Invoke,
   fault injection,18 phiênmin3 và timing cache5/7. Không bịa timing nếu ô không cấp
   phát được. Nếu chỉ một lỗi phần mềm mới, sửa có regression phù hợp.
4. `scripts/report_resume_completion.py` chỉ chạy được khi đủ3 results đã đạt.
   Cập nhật artifact/hash/report; commit riêng, bundle vềMac, push branch và xuất
   mộtMD cùngZIPsource vàoWindowsDownloads.

Mặc định phiên5–7 lần gõ, cache22400bytes feature ởPSRAM; thiếu đồng thuận trả
uncertain/class−1. Policy.65/.20/.80 chưa hiệu chuẩn micro. Min3 dành cho bài chức
năng đúng3recording/trái. Các5/7window timing lưu sẵn không phải5/7 tiếng gõ tay
độc lập, không tự nhân fixture thành dữ liệu thật. I2S/BLE chưa kiểm, không hỏi lại
micro vì người dùng đã nói khỏi. Không có bằng chứng target-microphone accuracy.

Tài liệu reviewA1–A9 trước nằm ở `reports/esp32s3_fullconfig/REPORT.md`; số đo cũ
là lịch sử và không thay cho HIL ứng viên mới. Nhánh hiện tại
`resume/antigravity-float32-20261213`; ML source canonical `/home/billy/CoCo`.
MD/ZIP snapshot có source; raw data/checkpoint/backup không vàoGit.
