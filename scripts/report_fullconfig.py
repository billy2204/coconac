"""Render the evidence-backed full configuration report. Does not run/tune models."""
from pathlib import Path
import json,hashlib,subprocess
ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'reports/esp32s3_fullconfig'
def main():
 a=json.loads((R/'audit.json').read_text());d=json.loads((R/'device-results.json').read_text());x=json.loads((R/'xlsx_audit.json').read_text());f=json.loads((R/'flash-manifest.json').read_text())
 lines=['''# CoCo — kiểm chứng review, full cấu hình và pipeline PCM trên ESP32-S3

Hoàn thiện: **12/12/2026, Asia/Ho_Chi_Minh**. Đây là thí nghiệm có log trên robot chip ESP32-S3, không phải thu âm micro. Không train lại, không chọn model, không dò ngưỡng; web/BLE và baseline cũ không bị sửa.

## 1. Kết luận

1. Đúng chip MAC `a4:cb:8f:e4:78:c8`, flash 16 MiB, PSRAM 8 MiB; backup nguyên flash còn nguyên và khớp SHA-256.
2. Đã thay bootloader/table theo quyền người dùng, ánh xạ toàn bộ 16 MiB: hai OTA slot 4 MiB, PCM data và coredump. CPU 240 MHz, QIO/OPI theo cấu hình core; dung lượng RAM được bật đầy đủ, không cố tình lấp đầy heap.
3. Model float32 gốc giữ nguyên hash; cả 3 lần reset đều khớp 54/54 nhãn, sai khác score tối đa 2,38e-7.
4. Ma trận sáu vị trí bộ nhớ đạt toàn bộ 30 Invoke/ô, nạp lại input trước mỗi lần.
5. Chip đã tự tính DSP từ PCM: cả hai tầng không đổi nhãn so PC chạy cùng front-end. Portable v1 đổi 2/54 nhãn so baseline và giảm argmax theo trái từ 14/18 xuống 13/18 trên test cũ.
6. Phiên kiểm tra dùng 3 bản ghi thật/trái, min_taps=3 theo yêu cầu: 14 trái được chấp nhận, trong đó 2 sai; 4 trái chưa chắc. Đây không phải nghiệm thu chính sách 5–7 gõ.
7. C6 bỏ qua vì không có chân I2S; cơ cấu gõ chưa chốt. Không có số đo âm thanh thật hay concurrent I2S/inference.
8. Nên giải quyết parity front-end và dữ liệu micro trước khi công bố độ chính xác hoặc train lại. Baseline zero-phase/hybrid chưa được chứng minh là bất khả thi để port; portable v1 ở đây là nhánh tham chiếu khác biệt được công bố rõ.

## 2. Kiểm chứng A1–A9

Các kết luận phần A áp dụng snapshot trước khi thêm firmware mới; bằng chứng nằm trong code cũ, audit JSON và log đo. Các helper audit lúc đầu chạy ở `/tmp`, không sửa pipeline/model trước khi hoàn tất audit.

| Mục | Kết luận | Bằng chứng và ý nghĩa |
|---|---|---|
| A1 | Đúng | `scripts/record_tap.py` dùng `sounddevice.sd.rec/sd.wait`, là sound card của máy chạy Python. Không có capture I2S trong repo ở snapshot ban đầu; cờ `--mic=inmp441` chỉ ghi metadata, không kết nối ESP32. Sau lượt này I2S vẫn chỉ là placeholder chưa cấu hình. |
| A2 | Đúng — chưa chốt | `PLAN.md` nói người gõ; `web/src/App.tsx` mô tả máy gõ/nút trên tay cầm. Không có thông tin người dùng chốt cơ cấu. Không tự chọn tay hay máy. |
| A3 | Đúng về khác biệt front-end | Baseline `sosfiltfilt`, onset hybrid/librosa và chuẩn hóa cửa sổ khác causal/energy. Phép đo ở bảng dưới dùng model cố định. Không kết luận không thể port baseline. |
| A4 | Đúng | CI phải theo 18 trái/5 trái, không coi 54 bản ghi độc lập. `MacroF1EarlyStopping` lưu/khôi phục weights tốt nhất theo chính validation fold, sau đó script chấm lại fold đó. Đây không phải outer validation độc lập. |
| A5 | Chưa đủ dữ kiện cho kết luận tổng quát | Test cũ có 2 trái sai cùng lớp cả 3 bản ghi và 1 trái sai cả 3 nhưng khác lớp. Accuracy tap và fruit đều 77,78%; không chứng minh multi-tap nói chung vô ích. Số sự kiện tự động bên dưới là candidate, chưa có ground truth đếm tiếng gõ. |
| A6 | Sai nếu hiểu mọi waveform đều 132.300 mẫu | Mỗi sheet có 122 cột đủ 132.300 giá trị và 5 cột chỉ 22.500. `orig_sr=44100` là tham số importer; workbook số liệu không tự xác nhận clock thu vật lý. WAV hiện tại đều 16 kHz, 366 file có 48.000 mẫu và 15 file có 8.164 mẫu. Importer trừ mean/peak-normalize trước resample; preprocessing lại peak-normalize cửa sổ. |
| A7 | Đúng, là rủi ro dữ liệu | CSV web dùng `groundTruth ?? labelMap[finalClass]`; giá trị dự đoán có thể thành label khi không có nhãn thật. Recorder có mặc định tuổi/nước/cơm. Chưa có bằng chứng dataset train hiện tại đã bị CSV này đầu độc. Không sửa web trong lượt này. |
| A8 | Đúng | Web auto-next mặc định 3, decoder giữ score >=60%, aggregate bỏ uncertain rồi majority vote; firmware mặc định min5, mean score>=0,65, margin>=0,20, agreement>=0,80. BLE packet chưa có fruit ID/state phiên. Xem `web-audit-evidence.json`. |
| A9 | Sai với giả thuyết importer làm mất hai ID | `CAL-067`, `CAL-086` vắng ngay cả header của cả 3 sheet Excel. Mỗi sheet chỉ có 127 header, tất cả parse được và đều có >=22.500 số. Các nhánh bỏ cột không làm mất hai ID đó trong nguồn đã kiểm tra. |

### A3 — causal filter + energy onset so baseline

Số đo trên Windows/Ubuntu WSL. Đơn vị sai khác feature là **natural-log mel power**, không phải dB. Model đã refit trên development; phần này đo drift, không đo generalization development.

| Tập | Bản ghi / trái | Mean của MAE từng bản ghi | Max absolute log-mel | Nhãn đổi so baseline |
|---|---:|---:|---:|---:|
''']
 for key,label in [('development','Development'),('test','Test lịch sử, chỉ báo cáo')]:
  v=a[key];lines.append(f"| {label} | {v['records']} / {v['fruits']} | {v['mean_record_logmel_mae']:.9f} | {v['max_logmel_abs']:.9f} | {v['oneway_energy_label_changes']} |\n")
 lines+=['''
### A4 — bất định và OOF theo trái

Wilson 95%: **14/18 = 77,78%, CI [54,79%; 91,00%]**; **2/5 = 40%, CI [11,76%; 76,93%]**. Đây là khoảng mô tả theo giả định trái độc lập; không hiệu chỉnh cho việc test đã bị xem lại nhiều vòng.

Không train lại: gộp mean probabilities từ ba `frequency_cnn_fold*_oof.npz`, 327 bản ghi / 109 trái. Đây là OOF của CNN từng fold trong architecture search, không phải OOF mới của ensemble refit.

Ma trận hàng=nhãn thật, cột=dự đoán; thứ tự premature, mature, overmature:

| Thật \\ dự đoán | Premature | Mature | Overmature |
|---|---:|---:|---:|
| Premature | 5 | 2 | 0 |
| Mature | 1 | 26 | 4 |
| Overmature | 1 | 12 | 58 |

OOF fruit accuracy **89/109 = 81,65%**, macro-F1 **0,77295**. Không dùng các kết quả này để chọn thêm model hoặc ngưỡng trong lượt này.

### A5 — lỗi ba bản ghi và đếm sự kiện

`test_tap_agreement.json` có đủ 18 trái. `CAL-023`, `CAL-028`: nhãn thật mature, dự đoán `[overmature, overmature, overmature]`. `CAL-090`: nhãn thật overmature, `[mature,mature,premature]`, sai cả ba nhưng không cùng lớp. `CAL-031`: `[premature,premature,mature]`; `CAL-001`: `[mature,premature,premature]`.

Detector cố định để audit: RMS80/hop16 sau HPF một chiều, peak height >=0,4*max, prominence>=0,2*max, khoảng cách >=150 ms. Không dò các ngưỡng theo nhãn. `records.json` lưu offset candidate cho từng WAV. Không có annotator nghe/đánh dấu 381 file nên **không gọi đây là số tiếng gõ thật đã xác minh**.

| Candidate / WAV | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Số WAV | 1 | 36 | 32 | 239 | 36 | 21 | 16 |

### A6/A9 — kiểm tra trực tiếp Excel

Đã stream toàn bộ 3 worksheet, không chỉ đọc metadata đã import. Năm ID có waveform ngắn trong cả ba sheet là `CAL-059..CAL-063` (22.500 giá trị/cột). Hai ID thiếu không có header nguồn. SHA workbook và số giá trị từng cột nằm trong `xlsx_audit.json`. Con số “mọi WAV 3 s” ở bàn giao trước là không chính xác; độ dài thực được giữ trong blob PCM mới.

## 3. Cấu hình trước/sau và budget đo được

| Hạng mục | Trước | Sau |
|---|---:|---:|
| Flash vật lý | 16.777.216 byte | 16.777.216 byte |
| CPU | 240 MHz | 240 MHz |
| PSRAM nhận được | 8.388.608 byte | 8.388.608 byte |
| Clock flash | 80 MHz | 80 MHz |
| App slot 0 / slot 1 | 1.310.720 / 1.310.720 byte | 4.194.304 / 4.194.304 byte |
| Data | SPIFFS 1.441.792 byte trong map 4 MiB | pcmdata 8.257.536 byte |
| Cuối bảng phân vùng | 0x400000 | 0x1000000 |

Bảng mới đọc ngược từ flash khớp hoàn toàn `partitions.csv` (`layout-after.json`). Full capacity nghĩa là bật đúng dung lượng và ánh xạ hết flash, không cố tình chiếm hết RAM đang trống.

| Partition | Offset | Size |
|---|---:|---:|
| nvs | 0x9000 | 0x5000 |
| otadata | 0xe000 | 0x2000 |
| app0 | 0x10000 | 0x400000 |
| app1 | 0x410000 | 0x400000 |
| pcmdata | 0x810000 | 0x7e0000 |
| coredump | 0xff0000 | 0x10000 |

Build `CPUFreq=240,USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=custom`. Arduino core 3.3.10 menu QIO quy định DIO ở bootstrap image, QIO ở `build.boot`; ROM in `mode:DIO` là đúng recipe. Không đổi sang FlashMode=dio. Dòng CLI “Maximum 16MB” không phải giới hạn slot OTA; preflight đã kiểm app nhỏ hơn 4 MiB.

| Budget | Kết quả |
|---|---:|
| App hiện tại trên chip | 676.032 byte |
| Headroom mỗi OTA slot cho cùng app | 3.518.272 byte |
| Payload model raw + zlib có trong app để thử ma trận | 90.428 + 74.932 byte |
| PCM/expected-feature blob trong data | 5.812.044 byte |
| Data còn trống sau blob | 2.445.492 byte |
| Model đã giải nén trong PSRAM | 90.428 byte |
| DSP workspace (sizeof, boot log) | 221.924 byte, PSRAM |
| PCM staging buffer | 96.000 byte, PSRAM |
| Arena reserve | 65.536 byte |
| Arena thực dùng mặc định PSRAM model / internal arena | 42.028 byte |
| Heap internal còn trống lúc pipeline chạy | 271.584 byte |
| Internal heap minimum qua toàn bộ ma trận | 175.628 byte |
| PSRAM còn trống khi pipeline chạy | 7.972.388 byte |
| PSRAM minimum qua ma trận | 7.904.800 byte |
| Stack high-water còn trống nhỏ nhất | 5.244 byte (StackType_t=1 byte) |

Raw backup: `/Users/billy2204/Documents/CoCo-hardware-backups/esp32s3-a4cb8fe478c8-20261211.bin`, **16.777.216 byte**, SHA-256 `b9a8afd33f8d78d1fcad77a7eebf8bdc247314cc4bdf785427587f26424c441e`. Backup không đưa vào Git hoặc báo cáo chứa dữ liệu riêng.

## 4. Ma trận vị trí bộ nhớ — chip thật

Mỗi ô warm-up rồi 30 Invoke trên cùng fixture, nạp lại input mỗi lần ngoài timer, kiểm output sau từng lần. P95 theo nearest-rank = phần tử 29/30. Bảng heap là khi engine và bản copy model tương ứng đang sống. PSRAM model cache chung vẫn tồn tại ở các ô khác.

| Model | Arena | Median ms | P95 ms | Arena used byte | Heap internal free | PSRAM free | Lỗi |
|---|---|---:|---:|---:|---:|---:|---:|
''']
 for v in d['matrix']:lines.append(f"| {v['model']} | {v['arena']} | {v['median_us']/1000:.3f} | {v['p95_us']/1000:.3f} | {v['arena_used']} | {v['free_internal']} | {v['free_psram']} | {v['failures']} |\n")
 lines+=['''
Các ô đều giữ nhãn và score error <=2,38e-7 trên fixture được time. Bài 54 mẫu đầy đủ chạy ở cấu hình mặc định PSRAM model/internal arena qua ba reset, không tuyên bố đã chạy đủ 54 mẫu trong mọi ô.

Cờ: sketch `-ffp-contract=off`; SDK config ghi `CONFIG_COMPILER_OPTIMIZATION_SIZE=y`, `CONFIG_NN_OPTIMIZATIONS=1`, CPU240; flags SDK nguyên văn được lưu kèm. TFLite Micro là archive prebuilt, không có debug producer strings hay command per-unit để xác minh độc lập mọi cờ đã dùng khi build archive. Archive hash, toàn bộ flags/config có trong `tflm-build-provenance.json`, `sdk-*.txt`. Không giả định cờ của sketch tái biên dịch thư viện prebuilt.

## 5. Hai tầng PCM → DSP → float32 model

Tầng 1: PC dùng baseline cắt/normalize 200 ms rồi đổi thành PCM16 để truyền; chip chỉ nhận PCM, tự tính log-mel 40x20. Tầng 2: nhận true-length PCM16 từ `data/raw`, chip tự causal SOS, energy onset, cắt cửa sổ và log-mel theo portable v1. PCM này là WAV đã resample/normalize khi import, không phải raw micro mới thu.

Portable v1 có định nghĩa Python tại `src/coco/portable_frontend.py` và C++ tại `frontend.h`. Zero-state SOS/clip; RMS80/hop16; first >=40% peak rồi lùi tới threshold15%; 10ms pre/190ms post; peak norm; Hann400 đặt giữa FFT512, hop160, **zero padding**, mel Slaney40/80..8000Hz, natural log(power+1e-6), lấy 20 frame đầu. Bảng mel/window/twiddle/coeff xuất từ PC. Native C++ đã so trước khi flash; reusable Python reference khớp bit với feature portable xuất ra cả 54 mẫu.

| Tầng | Feature max abs | Feature MAE | Max score error vs PC cùng front-end | Nhãn đổi vs PC cùng front-end | Nhãn đổi vs baseline | DSP mean ms | Invoke mean ms |
|---|---:|---:|---:|---:|---:|---:|---:|
''']
 for v in d['pipeline']:lines.append(f"| {v['layer']} | {v['feature_max']:.9f} | {v['feature_mae']:.9f} | {v['score_max']:.9f} | {v['pc_class_changes']} | {v['baseline_class_changes']} | {v['dsp_mean_us']/1000:.3f} | {v['invoke_mean_us']/1000:.3f} |\n")
 lines+=['''
Onset tầng 2 khớp PC 54/54. Hai bản ghi đổi nhãn so baseline: `CAL-009/1_condenser.wav` mature→premature và `CAL-001/2_condenser.wav` premature→mature. Baseline đúng 42/54 bản ghi; portable đúng 40/54 trên test cũ. Không chọn lại ngưỡng hay train để xóa drift. Đây là lý do **không coi portable v1 là thay thế production đã được nghiệm thu**.

### Phiên theo trái

Đúng 3 bản ghi riêng/trái, không lặp fixture để giả thành 5 gõ. `begin → enqueue → finish → Invoke → result`, min_taps=3 chỉ cho phép thử chức năng; các ngưỡng score/margin/agreement khác giữ nguyên, chưa calibrated.

- 18 phiên hoàn tất, không lỗi xử lý; 14 accepted / 4 uncertain.
- 12/14 accepted đúng, **2 accepted sai** (`CAL-023`, `CAL-028`); score lớp sai lần lượt khoảng 0,8624 và 0,9533.
- Mean-score argmax không reject đúng 13/18 trái, so baseline 14/18. Không tuyên bố tăng độ chính xác.
- Chi tiết từng trái và thời gian DSP/Invoke/aggregate có trong `sessions.txt` và `device-results.json`.

### Workload 5/7 cửa sổ — chỉ đo thời gian

Các workload dùng 5 hoặc 7 **bản ghi khác nhau thuộc nhiều trái**, không lặp lại một fixture, không phát label phiên. Chúng đo chi phí xử lý, không phải kết quả 5–7 lần gõ của một trái. Phép mean-score được dùng tạo checksum volatile để compiler không loại bỏ phép tính.

| Cửa sổ | DSP ms | Invoke ms | Gộp số học ms | Tổng ms |
|---|---:|---:|---:|---:|
''']
 for v in d['workloads']:lines.append(f"| {v['windows']} | {v['dsp_us']/1000:.3f} | {v['invoke_us']/1000:.3f} | {v['aggregate_us']/1000:.3f} | {v['total_us']/1000:.3f} |\n")
 lines+=['''
Tổng bao gồm đọc PCM/điều phối; các timer DSP/Invoke/gộp không bao gồm hết phần I/O đó. Không bao gồm thời gian chờ tiếng gõ, I2S, BLE/UI. Aggregation 3 bản ghi trong phiên thật của bài test đo khoảng 17–22 microsecond; workload5/7 chỉ đo mean-score math, không phải quyết định policy 5–7 gõ đã xác nhận.

### C1/C6 — nguồn âm thanh

Có interface `AudioSource` và `FixtureSource` đọc PCM từ partition. `I2SSource` là placeholder trả not configured, không driver/task/pin nào được khởi tạo vì thông tin chân để trống. Do đó **chưa kiểm tra concurrent I2S RX + Invoke, DMA overflow hay ghi âm thật**; chế độ thu/ghi PCM micro nằm ở C6 đã bỏ qua theo yêu cầu. Không tạo dữ liệu im lặng giả để gọi là thu I2S.

### C7 — lỗi

`faults.txt`: hash sai bị từ chối; zlib invalid bị từ chối; allocator failure injection bị chặn; queue 7 đầy từ chối cửa sổ 8; output NaN bị chặn; session fail không trả nhãn. Đây là fault injection, không phải cố gây cạn heap phần cứng. Chưa ép TFLM thật trả lỗi nội bộ trên graph hợp lệ; wrapper kiểm status/finite và session fail đã được kiểm tra đường trạng thái.

`R` tạo pending session; reset thật; `T` xác nhận pending=0/count=0/label_emitted=0. Ba reset cuối cùng đều pass baseline. Không có dữ liệu/nhãn cũ sống qua reset.

## 6. Câu hỏi cần người dùng chốt cho bước thu thật

1. Cơ cấu gõ là **tay hay máy**? Hiện chỉ ghi nhận mâu thuẫn tài liệu, chưa chọn thay.
2. Loại micro, nguồn/đấu dây và **BCLK / WS / SD** cụ thể là gì? Chưa có thì tiếp tục để C6 tắt.

Không cần chốt các điểm này để đọc kết quả PCM hiện tại. Chúng cần trước khi nối thu âm/cơ cấu gõ. Bước tiếp theo nên so chi phí port chính xác baseline buffered zero-phase/hybrid với việc dùng portable front-end cho dữ liệu micro mới; không tự train lại trong lượt này.

## 7. File thay đổi, tái lập và SHA

Nhánh: `test/esp32s3-fullconfig-pcm`. Revision được ghi trong `release.json` sau commit. Các file chính:

- `firmware/esp32s3_full/`: partition CSV, assets/tables, frontend, AudioSource, model runner, memory matrix, fault/session tests, build script và README.
- `src/coco/portable_frontend.py`: Python reference portable v1 tách riêng, không sửa baseline preprocessing.
- `scripts/audit_fullconfig_measure.py`, `audit_fullconfig_xlsx.py`, `export_fullconfig_fixtures.py`, `summarize_fullconfig.py`, `capture_fullconfig_serial.py`, `report_fullconfig.py`.
- `tests/firmware/fullconfig_dsp_test.cpp`: native DSP parity harness.
- `reports/esp32s3_fullconfig/`: audit, log thô, config/compiler provenance, manifests và báo cáo này.
- `artifacts/esp32s3_fullconfig/`: app/bootloader/partition/OTA metadata binaries nhỏ. Blob PCM **ngoài Git**, tạo lại bằng exporter; không có raw data/checkpoint mới trong Git.

Không sửa web/BLE; không ghi đè `artifacts/ensemble/` hay `reports/esp32s3_float/`. `baseline-preservation.json` ghi đối chiếu hash với Git revision đầu lượt.

Lệnh Windows/WSL (đọc README để chuẩn bị đường dẫn Excel/scratch):

```bash
cd /home/billy/CoCo
.venv/bin/python scripts/audit_fullconfig_measure.py
.venv/bin/python scripts/audit_fullconfig_xlsx.py
.venv/bin/python scripts/export_fullconfig_fixtures.py
g++ -std=c++17 -O2 -ffp-contract=off -Ifirmware/esp32s3_full tests/firmware/fullconfig_dsp_test.cpp firmware/esp32s3_full/assets.cpp -o /tmp/coco-full-audit/native_dsp
/tmp/coco-full-audit/native_dsp /mnt/c/Users/Billy/CoCo-fullconfig-artifacts/fixtures.bin
# Copy sketch to C:/Users/Billy/CoCo-full/esp32s3_full, then run build-windows.ps1.
python3 scripts/summarize_fullconfig.py
python3 scripts/report_fullconfig.py
```

Flash/serial trên Mac có USB, sau identity/backup preflight. Bootstrap `dio` dưới đây là recipe menu QIO của core 3.3.10, không phải đổi cấu hình runtime sang DIO:

```bash
uvx --from esptool esptool --port /dev/cu.usbmodem101 --baud 460800 write-flash --flash-mode dio --flash-size 16MB --flash-freq 80m \\
  0x0 esp32s3_full.ino.bootloader.bin 0x8000 esp32s3_full.ino.partitions.bin \\
  0xe000 boot_app0.bin 0x10000 esp32s3_full.ino.bin 0x810000 fixtures.bin
uv run --no-project --with pyserial python scripts/capture_fullconfig_serial.py --port /dev/cu.usbmodem101 --output reports/esp32s3_fullconfig
```

SHA-256 firmware cuối: **`eeeaa67f87dc50a0c2feb02f236c14db29ef348be667d95957f303abb6299a5e`**, 676.032 byte.
Model gốc: `44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432`.
Blob PCM: `8761c92080a2c77097511369ede672efe1b3f6c173b9ee257535509e06421a5c`, 5.812.044 byte.
Bảng phân vùng binary: `26abc0117f7ff8dd62bb5ee95af5ff1c747bcfacc3c4f418063e31ccc4822673`.
Bản đọc ngược boot/table sau flash: `3654c693209b133aa82cec4becd839cead962baf079be0171c3dd64084e4a5c4`.

`SHA256SUMS.json` có hash từng log, report, source và artifact trong lượt này. `flash-write.txt` xác minh lần ghi toàn bộ, `flash-final-app.txt` xác minh app cuối. Cập nhật cuối chỉ làm phép gộp benchmark observable bằng checksum; đã chạy lại toàn bộ kiểm tra trên đúng firmware hash cuối. Build đầu có một lỗi enum subtype SDK và đã sửa; phép kiểm native ban đầu phát hiện giả định padding reflect sai, đã sửa về default zero của librosa trước khi flash. Không có bước nào thất bại hai lần rồi tiếp tục bỏ qua quy tắc dừng.

## 8. Đề xuất BLE, chỉ là tài liệu — chưa sửa code

Gói control/result sau này cần protocol_version, fruit_id, sequence_id, session_state, frontend_id, model_sha256, valid_count, quality_flags, scores, decision và reason. Phân biệt recording_id với event_id, phân biệt predicted_label và ground_truth. Web hiển thị quyết định do firmware/backend phiên có thẩm quyền phát, thay vì tự có policy khác. CSV để ground truth trống nếu chưa có nhãn thật và ghi label_source rõ ràng.
''']
 text=''.join(lines).replace('trên robot chip ESP32-S3','trên chip ESP32-S3')
 (R/'REPORT.md').write_text(text)
 print('Rendered REPORT.md',len(text.encode('utf8')),'bytes')
if __name__=='__main__':main()
