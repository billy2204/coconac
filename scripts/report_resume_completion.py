"""Report measured F32 takeover completion; refuse to infer missing hardware results."""
from pathlib import Path
import hashlib,json,math,statistics
R=Path('reports/antigravity_resume');O=Path('artifacts/antigravity_resume');W=Path('/mnt/c/Users/Billy/CoCo-resume');C=Path('/home/billy/CoCo-training-cache/antigravity-resume-20261213')
def load(p):return json.loads(p.read_text())
def write(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
def stats(x):
    x=sorted(x);return {'n':len(x),'median_us':statistics.median(x),'p95_us':x[math.ceil(.95*len(x))-1]}
backup=load(R/'hardware_backup_20261214.json');flashed=load(R/'flash_20261214.json');model=load(O/'model_manifest.json');historical=load(R/'historical_test_results.json');lock=load(R/'selection_locked.json');test_count=load(R/'pytest_summary.json')['passed'];runs=[]
for i in range(1,4):
    p=W/f'hil-reset{i}'/'results.json';r=load(p);assert r['status']=='passed' and r['independent_reset_performed'] and r['records']==54
    assert any(model['model_sha256'] in line for line in r['boot_log']);assert r['continuous_i2s']['after']['active']=='1' and int(r['continuous_i2s']['after']['dma_overflows'])==0 and int(r['continuous_i2s']['after']['read_errors'])==0;runs.append(r);write(R/f'hil_reset{i}.json',r)
assert runs[1]['queued_session_discarded_by_hardware_reset']
signal=load(R/'i2s_signal_analysis.json')
vectors=[row for r in runs for row in r['vectors']];bench=[row for r in runs for row in r['benchmarks']];cells=[]
for w in range(3):
    for a in range(2):
        x=[b for b in bench if b['weight']==w and b['arena']==a];rows=[row for r in runs for row in r['memory_matrix'] if int(row['weight_mode'])==w and int(row['arena_mode'])==a]
        rec={'weights':['flash','PSRAM','internal'][w],'arena':['internal','PSRAM'][a],'status':'measured' if x else 'allocation_failed','runs':rows}
        if x:rec.update(stats([int(v['invoke_us']) for v in x]));rec['score_max_error']=max(v['score_max_error'] for v in x)
        cells.append(rec)
cache=[]
for taps in [5,7]:
    rows=[v for r in runs for v in r['cache_timings'] if int(v['taps'])==taps];cache.append({'windows':taps,'scope':'stored software fixtures; not independent physical hand taps','dsp':stats([int(v['window_dsp_sum_us']) for v in rows]),'invoke':stats([int(v['invoke_us']) for v in rows]),'end_invoke_and_aggregation':stats([int(v['total_us']) for v in rows]),'total_compute':stats([v['total_compute_us'] for v in rows])})
raw=[]
for r in runs:
    for item in r['raw_records']:
        rows=[v for v in r['vectors'] if v['mode']=='raw' and str(v['record'])==item['id']];detection=int(item['detect_us']);raw.append({'id':item['id'],'detection_us':detection,'all_events_dsp_us':sum(int(v['dsp_us']) for v in rows)-(len(rows)-1)*detection,'all_events_invoke_us':sum(int(v['invoke_us']) for v in rows)})
summary={'device':'ESP32-S3 rev0.2 a4:cb:8f:e4:78:c8, Windows COM5','independent_resets':3,'recordings_per_reset':54,'event_windows_per_reset':len(runs[0]['vectors'])//2,'score_max_error':max(max(v['score_max_error'],v.get('direct_score_max_error',0)) for v in vectors),'feature_max_error':max(v['feature_max_error'] for v in vectors),'all_event_labels_match_pc':True,'scope':'PCM replay numeric parity, not acoustic accuracy','memory_matrix':cells,'cache_sessions':cache,'raw_3s_processing':{'detection':stats([v['detection_us'] for v in raw]),'DSP_all_events':stats([v['all_events_dsp_us'] for v in raw]),'Invoke_all_events':stats([v['all_events_invoke_us'] for v in raw])},'info_after_reset':[r['info'] for r in runs],'fault_tests_per_reset':[r['fault_results'] for r in runs],'continuous_i2s':[r['continuous_i2s'] for r in runs],'physical_signal_capture':signal}
recent=load(R/'i2s_recheck_20261215.json')
summary['second_background_capture']=recent
assert recent['crc32_verified'] and recent['wav_round_trip_exact']
assert all(len(r['vectors']) == 2 * historical['event_windows'] for r in runs)
assert all(int(r['continuous_i2s']['after']['samples']) > int(r['continuous_i2s']['before']['samples']) for r in runs)
assert flashed['flashed'] and all(f"app_bytes={flashed['app_bytes']}" in r['info'] for r in runs)
assert hashlib.sha256((O/'esp32/esp32s3_resume.ino.bin').read_bytes()).hexdigest()==flashed['app_sha256']
assert summary['score_max_error']<=1e-4;write(R/'hardware_summary.json',summary)
model.update({'status':'hardware_verified_replay_and_I2S_signal_not_real_fruit_accuracy_validated','historical_accuracy_gate_passed':historical['accuracy_gate_passed'],'hardware_numeric_parity_passed':True,'accuracy_improvement_over_old_baseline':False});model.pop('proposed_usb_firmware_not_flashed',None);model['hardware_state']='3 independent replay resets and continuous INMP441 capture verified';write(O/'model_manifest.json',model)
historical['promotion']='hardware_numeric_gate_passed_research_candidate; labeled fruit validation on target microphone pending';write(R/'historical_test_results.json',historical)
write(R/'six_steps_completed.json',{'steps':[{'step':1,'status':'done','evidence':'hardware_backup_20261214.json'},{'step':2,'status':'done','evidence':'selection_locked.json; 5 configurations x 3 corrected grouped folds'},{'step':3,'status':'done_float32_per_user_request','evidence':'model_manifest.json; lossless zlib, no quantized tensors'},{'step':4,'status':'done','evidence':'ESP-DSP packed FFT/sparse float mel; ESP-NN integer speed claims excluded'},{'step':5,'status':'done_replay_and_background_signal_only','evidence':'3 independent resets, 54 recordings per reset plus I2S counters; hardware_summary.json'},{'step':6,'status':'done','evidence':f'{test_count} pytest, native C++ parity/session tests, final report'}]})
text=f'''# CoCo trên ESP32-S3 · 15/12/2026

**Đã xác nhận thu được tín hiệu nền từ INMP441 trong khi chạy mô hình float32.**
Trên 18 trái của tập kiểm tra cũ, mô hình dự đoán đúng 14 trái, ngang bản gốc.
Riêng lớp mature chỉ đúng 2/5. Chưa có tiếng gõ tay trên trái có nhãn từ micro này
để kết luận về độ chính xác thực tế.

## Hai lần thu tín hiệu thật

ESP32-S3 dùng Arduino-ESP32 3.3.10 và `ESP_I2S.h` ở chế độ master RX, chuẩn
Philips, 16 kHz, kênh trái. BCLK nối GPIO 42, WS nối GPIO 40 và DIN nối GPIO 41.
DMA trên lõi 0 ghi 480.000 mẫu vào bộ đệm vòng 30 giây trong PSRAM.
Lõi 1 chạy mô hình. Khi bật nguồn, board tự thu và ghi đè mẫu cũ trong RAM.

| Ngày và máy đọc USB | Mẫu | RMS (dBFS) | Đỉnh (dBFS) | Mẫu bằng 0 | Mẫu bão hòa |
|---|---:|---:|---:|---:|---:|
| 14/12 · Windows COM5 | {signal['samples']} | {signal['rms_dbfs']:.2f} | {signal['peak_dbfs']:.2f} | {signal['zero_samples']} | {signal['clipped_samples']} |
| 15/12 · Mac /dev/cu.usbmodem101 | {recent['samples']} | {recent['rms_dbfs']:.2f} | {recent['peak_dbfs']:.2f} | {recent['zero_samples']} | {recent['clipped_samples']} |

Cả hai tệp WAV 24 bit dài 3 giây giữ nguyên 24 bit cao của từng slot 32 bit.
Mẫu thứ hai có tối đa {recent['max_consecutive_zeros']} mẫu bằng 0 liên tiếp. Trong ba lượt kiểm tra dài
trước đó, số mẫu bằng 0 thay đổi giữa các lượt. Chỉ có bộ đếm tổng cho các lượt
này nên chưa xác định được nguyên nhân hay độ dài các đoạn yên lặng.
Chênh lệch mức nền chưa đủ để kết luận về độ nhạy hoặc tỷ lệ tín hiệu trên nhiễu.

Trong lúc chip chạy 30 lần suy luận trên đặc trưng đã biết, bộ đếm tăng khoảng
{signal['sample_rate_during_30_invoke']:.0f} mẫu/giây, trung bình {signal['concurrent_invoke_mean_us']/1000:.1f} ms/lần suy luận.
Bộ đếm cập nhật theo khối 256 mẫu. Cả hai lần thu đều không báo tràn DMA hay lỗi đọc.
Dữ liệu nền được lưu riêng, không gán nhãn hoặc đưa vào tập huấn luyện.

## Sáu bước tiếp quản phiên Antigravity

1. Sao lưu đủ 16 MiB flash trước khi ghi bằng ROM `--no-stub`. SHA-256 của bản sao là
   `{backup['sha256']}`.
2. So sánh 5 cấu hình qua 3 lượt chia nhóm theo trái. Chọn số epoch bằng tập
   validation bên trong mỗi lượt. Giữ CAL040 và CAL041 trùng dữ liệu cùng nhóm.
3. Chọn Spatial8k bằng dữ liệu phát triển, huấn luyện lại 4 epoch với seed 42.
   Tệp float32 có {model['model_bytes']:,} byte. Nén zlib còn {model['lossless_bytes']:,} byte.
   Giải nén khôi phục từng byte và chip kiểm tra SHA-256 khi khởi động.
4. Biên dịch cho ESP32-S3 240 MHz, flash 16 MiB, OPI PSRAM 8 MiB. Dùng ESP-DSP
   cho FFT. Trọng số và phép suy luận giữ float32.
5. Nạp firmware qua COM5. Sau mỗi lần trong 3 lần reset độc lập, phát lại 54 bản ghi
   với {summary['event_windows_per_reset']} sự kiện. Mọi nhãn sự kiện khớp PC. Sai lệch tuyệt đối lớn nhất
   là {summary['score_max_error']:.6g} cho điểm dự đoán và {summary['feature_max_error']:.6g} cho đặc trưng.
6. Trên Windows/WSL, {test_count} kiểm thử pytest đạt. Đối chiếu C++ trên 327 bản ghi
   phát triển với 948 sự kiện. Trên chip, kiểm tra CRC, NaN, im lặng, tràn hàng đợi,
   nhầm mã trái, hủy và reset giữa phiên. Mô phỏng lỗi hash, giải nén và cấp phát
   bộ nhớ để kiểm tra hành vi từ chối trả nhãn.

## So với mô hình gốc

| Mô hình | Dung lượng trước nén | Đúng theo trái | Macro F1 |
|---|---:|---:|---:|
| Baseline float32 | 90.428 byte | 14/18 | 0,6822 |
| Spatial8k float32 | 88.384 byte | 14/18 | 0,6822 |

Spatial8k có 21.171 tham số và đầu vào log-mel 40 × 20. Kiến trúc và cách xử lý
âm thanh đã thay đổi so với baseline. Nén zlib chỉ thay đổi cách lưu Spatial8k.
Tập 18 trái đã được dùng trong các nghiên cứu trước. Khoảng tin cậy Wilson 95%
cho 14/18 là 54,8–91,0%, cho 2/5 là 11,8–76,9%.

Trên dữ liệu phát triển, macro F1 trung bình là {lock['selected']['mean_clean_f1']:.4f} khi sạch
và {lock['selected']['mean_noise_f1']:.4f} khi thêm nhiễu ESC-50 ở 15 dB sau khi cắt sự kiện.
Thử nghiệm này chưa đánh giá khả năng tìm thời điểm gõ trong phòng có nhiễu.

## Firmware và bộ nhớ

Ứng dụng chiếm {flashed['app_bytes']:,} byte trong mỗi vùng OTA 4 MiB khi cài đặt.
SHA-256 của ứng dụng là `{flashed['app_sha256']}`.
Bản đo chứa cả mô hình thô lẫn bản nén để thử sáu cách đặt bộ nhớ.
Mặc định trọng số và vùng nhớ làm việc đều ở PSRAM để dành RAM nội cho DMA và USB.

| Trọng số | Vùng nhớ làm việc | Số lần suy luận | Trung vị (µs) | p95 (µs) |
|---|---|---:|---:|---:|
'''
for c in cells:
    text+=f"|{c['weights']}|{c['arena']}|{c.get('n',0)}|{c.get('median_us','—')}|{c.get('p95_us','—')}|\n"
text+='''
## Thời gian xử lý các cửa sổ đã lưu

| Cửa sổ | DSP (µs) | Suy luận (µs) | Tổng tính toán (µs) |
|---|---:|---:|---:|
'''
for c in cache:
    text+=f"|{c['windows']}|{c['dsp']['median_us']}|{c['invoke']['median_us']}|{c['total_compute']['median_us']}|\n"
text+='''
Đây là trung vị từ dữ liệu phát lại. Thời gian chờ người gõ nằm ngoài phép đo.
Mỗi phiên kiểm tra chức năng dùng 3 bản ghi khác nhau của cùng một trái.
Chế độ mặc định lưu tối đa 7 cửa sổ trong 22.400 byte PSRAM. Sau 5 lần gõ,
nếu thiếu đồng thuận có thể thêm 2 lần mà vẫn giữ các điểm đã tính.
Nếu vẫn chưa chắc chắn, trả về lớp −1. Các ngưỡng 0,65 cho điểm, 0,20 cho
chênh lệch và 0,80 cho đồng thuận chưa được hiệu chuẩn với micro này.

## Kế hoạch kiểm chứng trên trái thật

Đường thu micro và đường phân loại bằng dữ liệu phát lại đã được kiểm tra riêng.
Bước tiếp theo là kiểm tra phát hiện từng lần gõ từ bộ đệm với kích thích có
thời điểm đã biết. Sau đó thu 5–7 lần gõ tay mỗi trái, ghi mã trái, phiên, thiết bị,
vị trí gõ và nhãn độc lập. Chia nhóm theo trái trước khi huấn luyện. Chỉ dùng
dữ liệu huấn luyện cho tăng cường và hiệu chuẩn. Chọn mô hình trên validation.
Khóa tập kiểm tra mới và báo cáo riêng tỷ lệ từ chối, macro F1 và kết quả từng lớp.

## Tái lập và bằng chứng

Xem `firmware/esp32s3_resume/I2S_INPUT.md` và `reports/antigravity_resume/`.
Các tệp `hardware_summary.json`, `i2s_signal_analysis.json`, `i2s_recheck_20261215.json`
và `raw_log_manifest.json` ghi chỉ số và mã kiểm tra. Hai tệp WAV giữ riêng trong
Downloads trên Windows và Mac. Phần web và BLE nằm ngoài đợt kiểm tra này.

```sh
cd /home/billy/CoCo
CUDA_VISIBLE_DEVICES='' .venv/bin/python -m pytest -q
.venv/bin/python scripts/audit_i2s_snapshot.py ../CoCo-training-cache/mic-20261215
# Trên Windows, dùng đúng cổng hiện tại và firmware đã nạp để tạo ba bộ kết quả
# python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset1 --reset
# python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset2 --reset --queue-before-reset
# python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset3 --reset
# Tổng hợp lại trên WSL
.venv/bin/python scripts/report_resume_completion.py
```
'''
(R/'RESUME_STATUS.md').write_text(text)
print(text[:450])
