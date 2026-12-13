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
    assert any(model['model_sha256'] in line for line in r['boot_log']);runs.append(r);write(R/f'hil_reset{i}.json',r)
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
summary={'device':'ESP32-S3 rev0.2 a4:cb:8f:e4:78:c8, Windows COM5','independent_resets':3,'recordings_per_reset':54,'event_windows_per_reset':len(runs[0]['vectors'])//2,'score_max_error':max(max(v['score_max_error'],v.get('direct_score_max_error',0)) for v in vectors),'feature_max_error':max(v['feature_max_error'] for v in vectors),'all_event_labels_match_pc':True,'scope':'PCM replay numeric parity, not acoustic accuracy','memory_matrix':cells,'cache_sessions':cache,'raw_3s_processing':{'detection':stats([v['detection_us'] for v in raw]),'DSP_all_events':stats([v['all_events_dsp_us'] for v in raw]),'Invoke_all_events':stats([v['all_events_invoke_us'] for v in raw])},'info_after_reset':[r['info'] for r in runs],'fault_tests_per_reset':[r['fault_results'] for r in runs]}
assert summary['score_max_error']<=1e-4;write(R/'hardware_summary.json',summary)
model.update({'status':'hardware_verified_research_candidate_not_target_microphone_validated','historical_accuracy_gate_passed':historical['accuracy_gate_passed'],'hardware_numeric_parity_passed':True,'accuracy_improvement_over_old_baseline':False});write(O/'model_manifest.json',model)
historical['promotion']='hardware_numeric_gate_passed_research_candidate; target microphone validation pending';write(R/'historical_test_results.json',historical)
write(R/'six_steps_completed.json',{'steps':[{'step':1,'status':'done','evidence':'hardware_backup_20261214.json'},{'step':2,'status':'done','evidence':'selection_locked.json; 5 configurations x 3 corrected grouped folds'},{'step':3,'status':'done_float32_per_user_request','evidence':'model_manifest.json; lossless zlib, no quantized tensors'},{'step':4,'status':'done','evidence':'ESP-DSP packed FFT/sparse float mel; ESP-NN integer speed claims excluded'},{'step':5,'status':'done_replay_not_microphone','evidence':'3 independent resets, all54 recordings/events; hardware_summary.json'},{'step':6,'status':'done','evidence':f'{test_count} pytest, native C++ parity/session tests, final report'}]})
text=f'''# CoCo — hoàn tất tiếp quản Antigravity (14/12/2026)

Đã tiếp tục sáu bước của phiên99f57873-1ce4-4b6f-964e-a30d9a3463e1.
Model và suy luận giữ float32; nén zlib lossless, khôi phục đúng bit rồi kiểm SHA256.
Bản mới đạt14/18 trái trên test cũ, ngang baseline, chưa chứng minh chính xác hơn.
Lớp mature chỉ2/5; không đủ để nghiệm thu độ robust với tiếng gõ tay/micro đích.

## Sáu bước và bằng chứng

1. Backup mới đủ16MiB bằng ROM `--no-stub`, SHA256 `{backup['sha256']}`.
   Hai lỗi đọc stub trước được giữ trong log; nguyên nhân không được suy ra là do cáp.
2. So sánh5 cấu hình×3 outer folds, dừng epoch ở inner validation, gộp cặp
   CAL040/041 trùng. Train/val/test không chia chéo group/hash.
3. Chọn Spatial8k theo development; refit4 epochs/seed42. Đã xuất và kiểm float32,
   `{model['model_bytes']}`bytes, lossless `{model['lossless_bytes']}`bytes.
4. Build ESP32-S3,240MHz,16MiB flash,8MiB OPI PSRAM; ESP-DSP FFT và sparse mel F32.
5. Nạp COM5 sau backup;3 lần reset độc lập, mỗi lần54 recording/{summary['event_windows_per_reset']} event.
   Mọi nhãn theo event khớp PC; sai lệch score lớn nhất {summary['score_max_error']:.9g},
   sai lệch feature lớn nhất {summary['feature_max_error']:.9g}.
6.{test_count} pytest đạt; kiểm C++327 development/948 event và session state/cache đạt.
   CRC/NaN/silence/overflow/sai fruit/cancel được kiểm bằng payload thực.
   Hash mismatch, zlib cắt ngắn và null allocation được fault-inject; không phá model flash.

## Model so với bản chưa nén

Float32 gốc của ứng viên và bản giải nén là cùng byte: nén không làm giảm chính xác.
Model21171tham số, input40×20, FFT512/Hann400/hop160;80–8000Hz/log(x+1e-6).
Full baseline cũ90428bytes có14/18 trái,macroF1 0.682222; ứng viên88384bytes cũng
14/18,macroF1 0.682222. Đây còn là đổi kiến trúc/front-end, không được gọi là chỉ
nén baseline. Cả18 trái đã bị tái sử dụng bởi nghiên cứu trước; đây là audit lịch sử.
95% Wilson cho14/18 là54.8–91.0%; cho mature2/5 là11.8–76.9%.

CV development đã khóa: macroF1 sạch {lock['selected']['mean_clean_f1']:.6f},
stress15dB {lock['selected']['mean_noise_f1']:.6f}. Stress thêm ESC50 sau khi cắt event,
chưa chứng minh onset bền vững trong tiếng ồn phòng. Không chọn lại theo test cũ.

## Firmware và bộ nhớ

Flash app `{flashed['app_bytes']}`bytes, SHA256 `{flashed['app_sha256']}`.
Hai slot OTA4MiB, vùng PCM8,257,536bytes, coredump64KiB; tổng16MiB.
Bản đo chứa cả model F32 thô và bản packed để đo ma trận vị trí bộ nhớ. Không được
coi kích thước flash app chỉ bằng model packed. Cache7×800float=22400bytes ởPSRAM;
raw/filter ởPSRAM, FFT aligned ởRAM nội. Xem INFO để biết arena/heap/stack thực.

| Trọng số | Arena | Số Invoke | Median us | p95 us | Trạng thái |
|---|---|---:|---:|---:|---|
'''
for c in cells:text+=f"|{c['weights']}|{c['arena']}|{c.get('n',0)}|{c.get('median_us','—')}|{c.get('p95_us','—')}|{c['status']}|\n"
text+='\nBa reset đều kiểm SHA model; tensor không int8/uint8/int16. PCM16/CRC/index số nguyên\nchỉ thuộc vận chuyển dữ liệu. ESP-NN không cung cấp tăng tốc int8 cho model F32 này.\n\n## Cache và thời gian\n\n| Cửa sổ | DSP median us | Invoke median us | Tổng compute median us |\n|---|---:|---:|---:|\n'
for c in cache:text+=f"|{c['windows']}|{c['dsp']['median_us']}|{c['invoke']['median_us']}|{c['total_compute']['median_us']}|\n"
text+='''
Đây là timing bằng cửa sổ lưu sẵn, không phải số đo5–7 tiếng gõ tay độc lập.
Ba recording khác nhau mỗi trái được dùng cho18 phiên chức năng min_taps=3.
Phiên production min5, capacity7; cần đồng thuận/score/margin, nếu chưa đủ thì trả
uncertain/class−1. Policy .65/.20/.80 là mặc định kỹ thuật, chưa hiệu chuẩn micro.
WAVEADD tính DSP và giữ immutable feature; END mới Invoke. RESUME không chạy lại
năm score cũ. CRC/suy luận lỗi không phát nhãn; bộ nhớ vẫn được giữ theo một owner.

## Giới hạn và bước tiếp

Không có micro/I2S pin, không kiểm BLE/radio, không xác nhận pipeline gõ tay thật.
Không nhân bản fixture để giả thêm trái/lần gõ độc lập. Chưa có dữ liệu để đo lợi ích
chính xác thật của5–7 lần gõ. Cần dữ liệu target-microphone theo fruit/session/device
và nhãn thật; khóa test mới trước khi train. Giữ dữ liệu thô, không điền nhãn dự đoán
vào ground truth. Augment/noise chỉ từ train và không thể thay thế nhãn coconut mới.

Các đo chip là từ ESP32; kiểm C++/pytest/Keras là Windows/WSL. Tệp JSON và raw logs
có manifest SHA; không suy hiệu năng thiết bị từ PC. Source và artifacts ở nhánh
`resume/antigravity-float32-20261213`; baseline/web không bị sửa.

## Lệnh tái lập trên Windows/WSL

```sh
cd /home/billy/CoCo
# Không chạy lại historical selection/export để dò model theo test.
.venv/bin/python scripts/generate_resume_assets.py
CUDA_VISIBLE_DEVICES='' COCO_VERIFY_MODEL=artifacts/antigravity_resume/model_float32.tflite .venv/bin/python scripts/verify_resume_native.py
.venv/bin/python -m pytest -q
# Windows native, mỗi lần --reset là một reset độc lập:
# python verify_resume_hil.py --port COM5 --fixtures hil_fixtures.json.gz --output hil-reset1 --reset
.venv/bin/python scripts/report_resume_completion.py
```
'''
(R/'RESUME_STATUS.md').write_text(text)
print(json.dumps({k:v for k,v in summary.items() if k not in ('fault_tests_per_reset','info_after_reset')},indent=2))
