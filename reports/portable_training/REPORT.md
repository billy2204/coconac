# CoCo — kết quả training float32 portable-v1

Ngày: 12/12/2026 (Asia/Ho_Chi_Minh). Branch: `train/portable-float32-20261212`. Nền trước training: `12b4a9bb5918fc2744e743d310cfbac54605c0cd`. Code thực sự chạy training: `08a442f`; sau đó chỉ bổ sung kiểm tra dữ liệu và đóng gói/đường predict, không train lại hoặc đổi trọng số. Commit bàn giao cuối xem `git log -1` trên branch.

## Kết luận

Đã hoàn tất 9 fit CV (3 cấu hình × 3 fold) và refit ensemble 3 seed trên CUDA/RTX 3070. Cấu hình chọn bằng development là `multi_frequency`, CV macro-F1 theo trái **0,7844 ± 0,0941**. Đây là điểm single CNN seed42 có early stopping trên chính validation fold, không phải CV ensemble cuối hay ước lượng độc lập.

**Model mới chưa tốt hơn baseline ở mục tiêu chính.** Trên 18 trái test lịch sử, frontend portable-v1 lấy tiếng gõ đầu tiên mỗi WAV và trung bình 3 bản ghi/trái: model mới đúng **12/18 = 66,67%**, model cũ cùng frontend đúng **13/18 = 72,22%**. Lớp mature mới chỉ đúng **1/5**, cũ **2/5**. Không thay model đang chạy ESP32, không chọn cấu hình khác sau khi đã xem test.

Gom mọi sự kiện tự tách trong WAV đạt **14/18 = 77,78%**, macro-F1 **0,4933**, nhưng đây là phép đo thăm dò trên 171 cửa sổ tự tách, không phải phiên 5–7 tiếng gõ thật được xác nhận. Nó cũng không vượt macro-F1 baseline gốc. Confidence chưa hiệu chuẩn; CAL-028 sai nhưng xác suất lớp dự đoán khoảng **0,994**. Cache hay bỏ phiếu không tự sửa được sai lệch có hệ thống này.

## Dữ liệu và kiểm soát rò rỉ

- 381 WAV, 127 fruit IDs; development 327 WAV/109 trái, test cố định 54 WAV/18 trái. Test đã được dùng qua các vòng nghiên cứu trước, chỉ có 1 trái premature: không phải nghiệm thu độc lập hay bằng chứng độ chính xác ngoài thực tế.
- Phát hiện WAV giống hệt SHA-256 ở `CAL-040/3_condenser.wav` và `CAL-041/3_condenser.wav`, cả hai mature/development: `f286c2969586321edf6c056ed221d88511489e099ce85182a794fd71e26426f0`.
- Run đầu bị dừng trước khi mở test; CV/refit của run đó bị loại. `invalid_run1/NOTICE.json` và bản CV cũ được giữ rõ trạng thái invalid. Không sử dụng điểm run cũ để công bố.
- Run hợp lệ nối CAL-040/CAL-041 thành cùng nhóm split: 109 fruit IDs nhưng **108 nhóm chống trùng**. Các fold không giao fruit ID hoặc SHA-256 WAV. Development/test không có SHA-256 chung (`data_integrity.json`).
- Augment chỉ train fold: 4 bản thêm/cửa sổ; shift ±5ms, white noise SNR30–45dB, gain ±1,5dB rồi peak-normalize. Không tải ESC-50. Mean/std tính từ train rồi nhúng vào model. Mỗi trái có tổng trọng số bằng nhau trong lớp; mỗi lớp có tổng trọng số bằng nhau.
- Không dùng tuổi/nước/cơm minh họa làm feature hoặc ground truth. Không dùng audio mô phỏng thay kết quả dữ liệu thật.

## Protocol cố định trước test

Frontend portable-v1: causal high-pass Butterworth bậc4/80Hz, SOS float32 zero-state theo clip; RMS cửa sổ80/hop16; đỉnh đầu vượt40% max rồi đi lùi tới15%; cắt10ms trước/190ms sau, peak-normalize. Log-mel 40×20, FFT512, Hann400, hop160, mel80–8000Hz, center/zero-padding, natural log(x+1e-6). PC và chip đã đối chiếu frontend này trong báo cáo fullconfig trước; lượt này chưa chạy model mới trên chip.

Hai cấu hình multi lấy thêm các ứng viên sự kiện từ **train**: prominence20%, height40% max RMS, cách tối thiểu150ms, tối đa7/cả WAV. Những ứng viên này chưa được người gán nhãn xác nhận. Development tạo1.026 cửa sổ trước augment; mỗi fold validation luôn chỉ dùng tiếng đầu mỗi WAV. Không dùng multi-event validation để lựa chọn.

3-fold stratified trên nhóm chống trùng, seed42. Tối đa80 epoch, batch32, dropout0,3, Adam LR0,0007; early stop patience14 theo macro-F1 trung bình xác suất theo trái, hòa thì cross-entropy; LR plateau theo val_loss patience7. Sau chọn cấu hình, refit toàn bộ109 trái development, epoch cố định bằng median bestepoch3fold =21, seed42/17/73 rồi trung bình xác suất3CNN. Lưu `selection_locked.json` trước mở test. Không dò threshold, không calibration confidence, không chọn epoch trên test.

| Cấu hình | CV macro-F1 trung bình ± std theo trái | Median best epoch |
| --- | --- | --- |
| multi_frequency | 0.7844 ± 0.0941 | 21 |
| multi_wider | 0.7327 ± 0.1143 | 13 |
| first_frequency | 0.6960 ± 0.1374 | 12 |

| Fold | Cấu hình | Fruit macro-F1 | Fruit accuracy | Best epoch | Thời gian fit (s, PC) |
| --- | --- | --- | --- | --- | --- |
| 0 | first_frequency | 0.7192 | 69.44% | 1 | 9.8 |
| 0 | multi_frequency | 0.6868 | 80.56% | 8 | 13.6 |
| 0 | multi_wider | 0.6686 | 77.78% | 13 | 15.5 |
| 1 | first_frequency | 0.5173 | 63.89% | 12 | 9.8 |
| 1 | multi_frequency | 0.7549 | 83.33% | 21 | 18.4 |
| 1 | multi_wider | 0.6362 | 72.22% | 6 | 12.5 |
| 2 | first_frequency | 0.8515 | 89.19% | 31 | 14.5 |
| 2 | multi_frequency | 0.9116 | 89.19% | 30 | 21.5 |
| 2 | multi_wider | 0.8932 | 94.59% | 27 | 20.3 |

Không so sánh số CV cũ từ architecture_search như một phép đối chứng cùng fold: split cũ có nguy cơ CAL-040/041 qua hai phía, và cách chọn epoch/nhóm khác.

## So sánh test (PC/WSL)

| Model / frontend / cách gộp | Đúng bản ghi | Đúng trái | Fruit macro-F1 | Mature đúng |
| --- | --- | --- | --- | --- |
| Model cũ, frontend gốc zero-phase/hybrid (lịch sử) | 42/54 (77,78%) | 14/18 (77,78%) | 0,6822 | 2/5 |
| Model cũ, portable-v1, 1 event/WAV | 40/54 (74,07%) | 13/18 (72,22%) | 0,4415 | 2/5 |
| Model mới, portable-v1, 1 event/WAV — mục tiêu chính | 40/54 (74,07%) | 12/18 (66,67%) | 0,3654 | 1/5 |
| Model mới, mọi event tự tách/WAV — thăm dò | Không so tap 1:1 | 14/18 (77,78%) | 0,4933 | 3/5 |

Ma trận theo trái mới, hàng là thật/cột dự đoán theo thứ tự premature/mature/overmature: `[[0,1,0],[1,1,3],[0,1,11]]`. Premature0/1, mature1/5, overmature11/12. So với cũ trên cùng portable inputs, CAL-021 chuyển từ đúng sang sai; các nhãn trái khác giữ nguyên.

| Trái | Nhãn thật | Model mới | Model cũ portable | Max mean probability mới (chưa hiệu chuẩn) |
| --- | --- | --- | --- | --- |
| CAL-001 | premature | mature | mature | 0.757 |
| CAL-009 | mature | mature | mature | 0.980 |
| CAL-021 | mature | overmature | mature | 0.662 |
| CAL-023 | mature | overmature | overmature | 0.774 |
| CAL-028 | mature | overmature | overmature | 0.994 |
| CAL-031 | mature | premature | premature | 0.493 |
| CAL-046 | overmature | overmature | overmature | 0.989 |
| CAL-056 | overmature | overmature | overmature | 0.999 |
| CAL-059 | overmature | overmature | overmature | 0.992 |
| CAL-077 | overmature | overmature | overmature | 0.962 |
| CAL-080 | overmature | overmature | overmature | 0.994 |
| CAL-087 | overmature | overmature | overmature | 1.000 |
| CAL-090 | overmature | mature | mature | 0.787 |
| CAL-100 | overmature | overmature | overmature | 0.704 |
| CAL-104 | overmature | overmature | overmature | 0.995 |
| CAL-114 | overmature | overmature | overmature | 1.000 |
| CAL-116 | overmature | overmature | overmature | 1.000 |
| CAL-125 | overmature | overmature | overmature | 1.000 |

## Artifact và kiểm tra

- `artifacts/portable_training/model_float32.tflite`: **91.196 byte**, 19.617 tham số ensemble.
- SHA-256: `e49050282c7c9d8522b2921dd8cbaf7ca693416e027a49b02505216ff638f96c`.
- Lossless zlib: **74.907 byte**, giải nén khớp byte tuyệt đối. Carray nằm `esp32/model_data.*`; đây là trọng số xuất sẵn, không phải firmware đã test.
- Tensor tính toán float32; có int32 cho shape/index. Không có tensor int8/uint8/int16. PCM16 là dữ liệu âm thanh đầu vào.
- Keras vs TFLite reference trên tất cả cửa sổ test: max abs score error `5.36441803e-07`, nhãn khớp toàn bộ. Default TFLite vs reference trên54 cửa sổ chính: maxerror `3.57627869e-07`, 54/54 nhãn khớp.
- Input từ đường CLI mới khớp bit toàn bộ54 feature đã lưu. Manifest chọn đúng portable-v1 và kiểm SHA model. WAV sai sample rate/kênh/subtype, im lặng, config sai bị từ chối. Legacy model không có manifest vẫn dùng frontend cũ.
- 9 pytest đạt: inference_input, preprocessing, features/split; compileall đạt. Smoke predict thật CAL-001/1_condenser.wav → mature0,9620 (đây là **dự đoán sai** vì nhãn thật premature, không phải QA accuracy).
- PC TFLite một lượt54 mẫu trung bình `0.04458`ms; gồm invoke đầu, không tách warm-up và không phải benchmark chuẩn. **Chưa đo thời gian/arena model mới trên ESP32**. Số~186ms của firmware trước thuộc model cũ.
- Không ghi đè artifacts/ensemble, reports/esp32s3_float, firmware hay web. Firmware baseline trên chip giữ nguyên.

Môi trường: Python3.12.16, TensorFlow2.19.1 CUDA build12.5.1/cuDNN9, WSL2, RTX3070/8192MiB, driver617.14. `environment.json`, `requirements-frozen.txt`, `train-output.txt` lưu bằng chứng; `SHA256SUMS` lưu hash source/artifact/log.

## File thay đổi và tái lập

Code: scripts/train_portable_float32.py, scripts/predict.py, src/coco/inference_input.py, tests/test_inference_input.py. Reports mới vào reports/portable_training; deployment candidate mới vào artifacts/portable_training. Checkpoint `.keras` giữ ngoàiGit ở Windows/WSL. Trọng số float32 TFLite/zlib, vectors, Carray được commit trên nhánh riêng. Manifest/config xuất sau train để ngăn frontend mismatch; bản nguồn sau cùng thêm assert SHA development/test trước training, đã đối chiếu assert đó trên dữ liệu hiện tại nhưng không chạy lại fit.

Trên Windows SSH/WSL repo `/home/billy/CoCo`, dùng môi trường đã cài theo AGENTS.md:

```bash
# Chỉ dự đoán và kiểm tra, không thay trọng số:
.venv/bin/python scripts/predict.py data/raw/CAL-001/1_condenser.wav --model artifacts/portable_training/model_float32.tflite
.venv/bin/python -m pytest -q tests/test_inference_input.py tests/test_preprocessing.py tests/test_features_and_split.py
sha256sum -c reports/portable_training/SHA256SUMS
# Train lại sẽ ghi đè output cùng thư mục: sao lưu cả reports/portable_training
# và artifacts/portable_training trước, hoặc dùng checkout riêng có dữ liệu thật.
TF_CPP_MIN_LOG_LEVEL=3 MPLBACKEND=Agg .venv/bin/python scripts/train_portable_float32.py
```

GPU seed được đặt; không ép TensorFlow deterministic ops, do đó không hứa tái train ra hash trọng số giống tuyệt đối. Kiểm tra số học bằng artifact/vectors đã đóng băng.

## Hướng tiếp theo cho độ chính xác

1. Ưu tiên thu tập dữ liệu từ đúng micro/cơ cấu gõ/môi trường đích: lưu PCM và nhãn thật độc lập, mỗi trái5–7 tiếng gõ riêng; tăng số trái premature/mature. Cần quyết định micro/chânI2S và cơ cấu gõ trước khi nối capture thật.
2. Người gán nhãn kiểm các sự kiện tự tách và kiểm tiêu chí maturity. Một WAV dài không tự tạo thêm trái độc lập, gõ lặp cùng vị trí không đảm bảo lỗi độc lập.
3. Chốt một holdout mới từ trái/buổi thu độc lập. Đánh giá model/teacher lớn trên development, chọn ở validation; distillation/structured pruning float32 là các thí nghiệm sau, chưa train trong lượt này. Không hứa model lớn sẽ tốt hơn khi chưa đo.
4. Dùng dự đoán ngoài fold để thiết kế quality gate/uncertain và calibration, rồi khóa trước holdout mới. 5–7 tap chỉ được công bố khi có phiên thật; đo cả accuracy theo trái và tỷ lệ từ chối.
5. Cache PCM/features giúp không mất tiếng gõ và cho phép đợi rồi gộp; không coi đó là tăng accuracy đã được chứng minh. Chưa mở rộng model chỉ để lấp flash/PSRAM: dung lượng còn dư không khắc phục thiếu dữ liệu nhãn độc lập.

## Phụ lục: code và protocol cho AI review

Các block sau là source cuối sau bổ sung đóng gói. Trọng số/refit của run hợp lệ vẫn là source08a442f; xem mô tả các thay đổi đóng gói phía trên. JSON/log đầy đủ nằm cùng thư mục report.

### scripts/train_portable_float32.py

```python
"""Train/validate portable-front-end float32 models on Windows/WSL CUDA.

Architecture/data variants are selected on grouped development CV. The existing
18-fruit test is opened only after selection and refit are locked. It remains a
historically reused test, not independent device-domain confirmation.
"""
from __future__ import annotations
import os,json,time,hashlib,zlib
from dataclasses import asdict
import yaml
from pathlib import Path
import numpy as np,pandas as pd,soundfile as sf
from scipy.signal import sosfilt,find_peaks
import tensorflow as tf
from sklearn.model_selection import StratifiedKFold
from coco.config import PipelineConfig
from coco.datasets import discover_dataset,group_stratified_split,verify_no_group_leakage
from coco.portable_frontend import SOS,energy_rms,portable_window
from coco.preprocessing import extract_tap_window,normalize_amplitude
from coco.features import extract_log_mel
from coco.augmentation import augment_waveform
from coco.models.cnn import build_small_cnn
from coco.evaluation import compute_metrics,evaluate_fruit_level
from coco.export_tflite import export_tflite_float32,export_c_array

ROOT=Path(__file__).resolve().parents[1]
REP=ROOT/'reports/portable_training';OUT=ROOT/'artifacts/portable_training'
CANDIDATES=[{'name':'first_frequency','events':'first','channels':[8,16,32]}, {'name':'multi_frequency','events':'multi','channels':[8,16,32]}, {'name':'multi_wider','events':'multi','channels':[16,24,32]}]

def write(name,data):
    (REP/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')

def prepare(frame,cfg):
    windows=[];labels=[];fruits=[];first=[];manifest=[]
    for r in frame.itertuples():
        pcm,sr=sf.read(r.filepath,dtype='int16');assert sr==16000 and pcm.ndim==1
        signal=pcm.astype(np.float32)/np.float32(32768)
        w,onset=portable_window(signal)
        filtered=sosfilt(SOS,signal).astype(np.float32);rms=energy_rms(filtered)
        peaks,_=find_peaks(rms,height=.4*float(rms.max()),prominence=.2*float(rms.max()),distance=150)
        onsets=[onset];threshold=max(np.float32(1e-7),np.float32(.15)*rms.max())
        for peak in peaks:
            k=int(peak)
            while k>0 and rms[k-1]>=threshold:k-=1
            at=k*16
            if all(abs(at-other)>80 for other in onsets) and len(onsets)<7:onsets.append(at)
        for j,at in enumerate(onsets):
            window=w if j==0 else normalize_amplitude(extract_tap_window(filtered,onset_sample=at))
            if not np.any(window):continue
            windows.append(window);labels.append(int(r.label));fruits.append(str(r.coconut_id));first.append(j==0)
            manifest.append({'fruit':str(r.coconut_id),'label':int(r.label),'source':str(r.filepath),'source_sha256':hashlib.sha256(Path(r.filepath).read_bytes()).hexdigest(),'onset':int(at),'first':j==0})
    return np.array(windows,np.float32),np.array(labels),np.array(fruits),np.array(first,bool),manifest

def duplicate_groups(frame):
    parent={str(x):str(x) for x in frame.coconut_id.unique()}
    def root(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]];x=parent[x]
        return x
    hashes={};duplicates=[];source_hash={}
    for row in frame.itertuples():
        key=str(row.coconut_id);digest=hashlib.sha256(Path(row.filepath).read_bytes()).hexdigest();source_hash[str(row.filepath)]=digest
        if digest in hashes:
            other=hashes[digest]
            if other!=key:
                a,b=root(key),root(other);parent[max(a,b)]=min(a,b)
                duplicates.append({'fruits':[other,key],'sha256':digest})
        else:hashes[digest]=key
    return {key:root(key) for key in parent},source_hash,duplicates

def features(windows,cfg):
    return np.stack([extract_log_mel(w,cfg=cfg.features) for w in windows])[...,None]

def training_arrays(windows,labels,fruits,cfg,seed):
    rng=np.random.default_rng(seed);xx=[features(windows,cfg)]
    for _ in range(4):
        augmented=[normalize_amplitude(augment_waveform(w,cfg.augmentation,rng=rng)) for w in windows]
        xx.append(features(augmented,cfg))
    x=np.concatenate(xx);y=np.tile(labels,5);f=np.tile(fruits,5)
    counts=pd.Series(f).value_counts().to_dict();fruit_labels={key:int(y[np.flatnonzero(f==key)[0]]) for key in counts}
    class_counts=np.bincount(list(fruit_labels.values()),minlength=3)
    weights=np.array([1/(counts[key]*class_counts[fruit_labels[key]]) for key in f],np.float32)
    weights*=len(weights)/weights.sum()
    assert np.isfinite(x).all() and np.isfinite(weights).all()
    return x,y,weights

def fruit_arrays(f,y,p):
    ids=np.unique(f);return np.array([int(y[np.flatnonzero(f==key)[0]]) for key in ids]),np.array([p[f==key].mean(0) for key in ids])

class FruitEarlyStop(tf.keras.callbacks.Callback):
    def __init__(self,x,y,f,patience=14):
        super().__init__();self.x=x;self.y=y;self.f=f;self.patience=patience;self.best=-1.;self.loss=float('inf');self.wait=0;self.epoch=0;self.weights=None;self.history=[]
    def on_epoch_end(self,epoch,logs=None):
        p=self.model.predict(self.x,verbose=0);y,fp=fruit_arrays(self.f,self.y,p)
        from sklearn.metrics import f1_score
        score=float(f1_score(y,fp.argmax(1),labels=[0,1,2],average='macro',zero_division=0));loss=float(-np.log(np.clip(fp[np.arange(len(y)),y],1e-7,1)).mean())
        self.history.append({'epoch':epoch+1,'fruit_macro_f1':score,'fruit_cross_entropy':loss})
        if score>self.best+1e-7 or (abs(score-self.best)<=1e-7 and loss<self.loss):
            self.best=score;self.loss=loss;self.epoch=epoch+1;self.weights=self.model.get_weights();self.wait=0
        else:self.wait+=1
        if (epoch+1)%10==0:print('EPOCH',epoch+1,'fruit_f1',round(score,4),'best',round(self.best,4),flush=True)
        if self.wait>=self.patience:self.model.stop_training=True
    def on_train_end(self,logs=None):
        if self.weights is not None:self.model.set_weights(self.weights)

def main():
    os.chdir(ROOT);REP.mkdir(exist_ok=True);OUT.mkdir(exist_ok=True)
    gpu=tf.config.list_physical_devices('GPU');assert gpu,'Windows/WSL CUDA GPU required'
    for g in gpu:tf.config.experimental.set_memory_growth(g,True)
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
    cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml')
    train,val,test=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
    verify_no_group_leakage([train,val,test]);dev=pd.concat([train,val],ignore_index=True)
    plan={'candidates':CANDIDATES,'selection':'mean 3-fold development fruit macro-F1 on first portable-v1 window from each of three recordings; tie: mean fruit cross entropy','primary_inference_frontend':'portable-v1 first-event; matches existing chip implementation','extra_event_use':'training only, plus exploratory multi-event test report after lock','augmentation':'four copies, train fold only; shift/noise/gain then peak-normalize; white noise only','weighting':'equal total weight per fruit within class; equal class total weight','folds':3,'fold_seed':42,'training_seed':42,'max_epochs':80,'patience':14,'refit_seeds':[42,17,73],'refit_epochs':'median best epoch of selected candidate across folds','old_test_fruits':sorted(test.coconut_id.unique().tolist()),'no_int8':True,'no_new_microphone_data':True,'historical_test_reused':True}
    assert dev.groupby('coconut_id').label.nunique().max()==1
    _,all_hashes,_=duplicate_groups(pd.concat([dev,test],ignore_index=True))
    dev_hashes={all_hashes[str(p)] for p in dev.filepath};test_hashes={all_hashes[str(p)] for p in test.filepath}
    assert not dev_hashes&test_hashes, 'Identical WAV crosses development/test boundary'
    groups,source_hash,duplicates=duplicate_groups(dev)
    plan['duplicate_grouping']={'connected_by_identical_wav_sha256':duplicates,'independent_split_groups':len(set(groups.values()))}
    write('experiment_plan.json',plan)
    W,Y,F,ISFIRST,manifest=prepare(dev,cfg);X=features(W,cfg);write('development_events.json',manifest)
    print('DEVELOPMENT',len(dev),'recordings',len(W),'event windows',len(set(F)),'fruits',flush=True)
    fruit=dev.groupby('coconut_id',as_index=False).label.first();fruit['group']=fruit.coconut_id.map(groups)
    assert fruit.groupby('group').label.nunique().max()==1
    split_groups=fruit.groupby('group',as_index=False).label.first();results=[];fold_manifest=[]
    for fold,(ti,vi) in enumerate(StratifiedKFold(3,shuffle=True,random_state=42).split(split_groups,split_groups.label)):
        train_groups=set(split_groups.iloc[ti]['group']);val_groups=set(split_groups.iloc[vi]['group'])
        tids=set(fruit[fruit['group'].isin(train_groups)].coconut_id);vids=set(fruit[fruit['group'].isin(val_groups)].coconut_id)
        th={source_hash[str(p)] for p in dev[dev.coconut_id.isin(tids)].filepath};vh={source_hash[str(p)] for p in dev[dev.coconut_id.isin(vids)].filepath};assert not th&vh
        assert not tids&vids and not (tids|vids)&set(test.coconut_id)
        fold_manifest.append({'fold':fold,'train':sorted(tids),'validation':sorted(vids)})
        validation=np.isin(F,list(vids))&ISFIRST
        for candidate in CANDIDATES:
            tf.keras.backend.clear_session();tf.keras.utils.set_random_seed(42)
            mask=np.isin(F,list(tids))&(ISFIRST if candidate['events']=='first' else True)
            xt,yt,sw=training_arrays(W[mask],Y[mask],F[mask],cfg,100+fold)
            model=build_small_cnn(channels=tuple(candidate['channels']),head='frequency',dropout_rate=.3,learning_rate=.0007,input_mean=float(xt.mean()),input_std=float(xt.std()))
            cb=FruitEarlyStop(X[validation],Y[validation],F[validation]);start=time.time()
            print('TRAIN',fold,candidate['name'],'events',int(mask.sum()),'augmented',len(yt),'params',model.count_params(),flush=True)
            model.fit(xt,yt,sample_weight=sw,batch_size=32,epochs=80,validation_data=(X[validation],Y[validation]),callbacks=[cb,tf.keras.callbacks.ReduceLROnPlateau(monitor='val_loss',factor=.5,patience=7,min_lr=1e-5)],verbose=0)
            p=model.predict(X[validation],verbose=0)
            metrics=evaluate_fruit_level(F[validation],Y[validation],p,cfg.class_names())
            result={'fold':fold,'candidate':candidate['name'],'fruit_macro_f1':metrics['macro_f1'],'fruit_accuracy':metrics['accuracy'],'fruit_cross_entropy':cb.loss,'best_epoch':cb.epoch,'seconds':time.time()-start,'parameters':model.count_params(),'validation_fruit_metrics':metrics}
            results.append(result);write('cv_results.json',results);write(f'{candidate["name"]}_fold{fold}_history.json',cb.history)
            np.savez_compressed(REP/f'{candidate["name"]}_fold{fold}_oof.npz',fruits=F[validation].astype(str),labels=Y[validation],probabilities=p)
            print('CV_RESULT',json.dumps(result),flush=True)
    write('folds.json',fold_manifest)
    ranked=[]
    for candidate in CANDIDATES:
        rr=[r for r in results if r['candidate']==candidate['name']]
        ranked.append({'candidate':candidate,'mean_fruit_macro_f1':float(np.mean([r['fruit_macro_f1'] for r in rr])),'std_fruit_macro_f1':float(np.std([r['fruit_macro_f1'] for r in rr])),'mean_fruit_cross_entropy':float(np.mean([r['fruit_cross_entropy'] for r in rr])),'refit_epochs':int(np.median([r['best_epoch'] for r in rr]))})
    ranked.sort(key=lambda r:(-r['mean_fruit_macro_f1'],r['mean_fruit_cross_entropy']))
    choice=ranked[0];write('selection_locked.json',{'ranking':ranked,'selected':choice,'test_opened_for_this_run':False})
    print('SELECTION_LOCKED',json.dumps(choice),flush=True)
    candidate=choice['candidate'];mask=ISFIRST if candidate['events']=='first' else np.ones(len(Y),bool)
    xt,yt,sw=training_arrays(W[mask],Y[mask],F[mask],cfg,777);members=[]
    for seed in (42,17,73):
        tf.keras.utils.set_random_seed(seed)
        model=build_small_cnn(channels=tuple(candidate['channels']),head='frequency',dropout_rate=.3,learning_rate=.0007,input_mean=float(xt.mean()),input_std=float(xt.std()))
        model.name=f'portable_member_{seed}'
        model.fit(xt,yt,sample_weight=sw,batch_size=32,epochs=choice['refit_epochs'],verbose=0)
        model.save(OUT/f'member_{seed}.keras');members.append(model);print('REFIT_DONE',seed,flush=True)
    inp=tf.keras.Input(shape=(40,20,1),name='portable_log_mel')
    model=tf.keras.Model(inp,tf.keras.layers.Average()([m(inp,training=False) for m in members]),name='portable_float32_ensemble')
    model.save(OUT/'cnn_model.keras');model_path=export_tflite_float32(model,OUT/'model_float32.tflite')
    b=model_path.read_bytes();(OUT/'model_float32.tflite.zlib').write_bytes(zlib.compress(b,9));export_c_array(model_path,OUT/'esp32/model_data.h',OUT/'esp32/model_data.cc')
    cfg.training.dropout_rate=.3;cfg.training.learning_rate=.0007;cfg.training.epochs=choice['refit_epochs'];cfg.training.cnn_channels=tuple(candidate['channels']);cfg.augmentation.esc50_prob=0.0
    (OUT/'config.yaml').write_text(yaml.safe_dump(asdict(cfg),sort_keys=False))
    manifest={'frontend_id':'portable-v1','class_names':list(cfg.class_names()),'models':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (model_path,OUT/'cnn_model.keras')},'precision':'float32','status':'research_candidate_not_promoted','selection_report':'../../reports/portable_training/selection_locked.json'}
    (OUT/'model_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    # Open the frozen historical test only after the selection/refit protocol is fixed.
    TW,TY,TF,TFIRST,tm=prepare(test,cfg);TX=features(TW,cfg);write('test_events.json',tm)
    it=tf.lite.Interpreter(model_path=str(model_path),experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors()
    assert not any(v['dtype'] in (np.int8,np.uint8,np.int16) for v in it.get_tensor_details())
    ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index'];tp=[]
    for x in TX:it.set_tensor(ii,x[None]);it.invoke();tp.append(it.get_tensor(oi)[0].copy())
    tp=np.array(tp);kp=model.predict(TX,verbose=0)
    assert np.max(np.abs(kp-tp))<1e-4 and np.array_equal(kp.argmax(1),tp.argmax(1))
    baseline=tf.lite.Interpreter(model_path='artifacts/ensemble/model_float32.tflite',experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);baseline.allocate_tensors();bi=baseline.get_input_details()[0]['index'];bo=baseline.get_output_details()[0]['index'];bp=[]
    for x in TX[TFIRST]:baseline.set_tensor(bi,x[None]);baseline.invoke();bp.append(baseline.get_tensor(bo)[0].copy())
    bp=np.array(bp)
    report={'selection':choice,'ranking':ranked,'gpu':[str(g) for g in gpu],'development_fruits':len(set(F)),'development_events':len(W),'split_groups':len(set(groups.values())),'duplicate_groups':duplicates,'test_fruits':len(set(TF)),'test_recordings':int(TFIRST.sum()),'selected_first_event_tap':compute_metrics(TY[TFIRST],tp[TFIRST].argmax(1),cfg.class_names()),'selected_first_event_fruit':evaluate_fruit_level(TF[TFIRST],TY[TFIRST],tp[TFIRST],cfg.class_names()),'baseline_portable_first_event_tap':compute_metrics(TY[TFIRST],bp.argmax(1),cfg.class_names()),'baseline_portable_first_event_fruit':evaluate_fruit_level(TF[TFIRST],TY[TFIRST],bp,cfg.class_names()),'selected_multi_event_fruit_exploratory':evaluate_fruit_level(TF,TY,tp,cfg.class_names()),'model_bytes':len(b),'lossless_bytes':len(zlib.compress(b,9)),'model_sha256':hashlib.sha256(b).hexdigest(),'keras_vs_tflite_max_error':float(np.max(np.abs(kp-tp))),'parameters':model.count_params(),'limitations':['Historically reused 18-fruit test; one premature fruit.','No independent target-microphone recordings.','Extra events are algorithmic candidates, not human-confirmed taps.','One shared WAV joins CAL-040/CAL-041 into one split group; 109 fruit IDs but108 split groups.','CV fold used for early stopping and model selection; not outer unbiased CV.','No new confidence calibration or 5-to-7 tap accuracy claim.','New model not installed on ESP32 by this training script.']}
    report['baseline_original_frontend_historical']=json.loads(Path('reports/esp32s3_float/comparison.json').read_text())['full_float32_fruit']
    write('evaluation_summary.json',report)
    np.savez_compressed(OUT/'verification_vectors.npz',inputs=TX[TFIRST],probabilities=tp[TFIRST],fruits=TF[TFIRST].astype(str),labels=TY[TFIRST])
    print('TRAINING_COMPLETED',json.dumps(report),flush=True)
if __name__=='__main__':main()

```

### src/coco/inference_input.py

```python
"""Select the declared model frontend; legacy models keep their original path."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import soundfile as sf

from coco.config import FeatureConfig, PipelineConfig
from coco.features import extract_log_mel
from coco.portable_frontend import features_from_pcm16
from coco.preprocessing import preprocess_file


def prepare_model_input(
    wav_path: str | Path, model_path: str | Path, cfg: PipelineConfig
) -> np.ndarray:
    """Return one model input, rejecting incompatible portable WAV/config/model files."""
    model_path = Path(model_path)
    manifest_path = model_path.parent / "model_manifest.json"
    if not manifest_path.exists():
        waveform = preprocess_file(wav_path, cfg=cfg.audio)
        feature = extract_log_mel(waveform, sr=cfg.audio.sample_rate, cfg=cfg.features)
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("frontend_id") != "portable-v1":
            raise ValueError("Unsupported model frontend in model_manifest.json")
        expected = manifest.get("models", {}).get(model_path.name)
        actual = hashlib.sha256(model_path.read_bytes()).hexdigest()
        if not expected or expected != actual:
            raise ValueError("Model is absent from manifest or its SHA-256 differs")
        if (cfg.audio.sample_rate != 16000 or
                asdict(cfg.features) != asdict(FeatureConfig()) or
                list(cfg.class_names()) != manifest.get("class_names")):
            raise ValueError("Config differs from the fixed portable-v1 feature/class contract")
        info = sf.info(wav_path)
        if info.samplerate != 16000 or info.channels != 1 or info.subtype != "PCM_16":
            raise ValueError("portable-v1 requires mono 16 kHz PCM16 WAV (no implicit resampling)")
        pcm, _ = sf.read(wav_path, dtype="int16")
        feature, _ = features_from_pcm16(pcm)
    return feature[np.newaxis, ..., np.newaxis].astype(np.float32)

```

### scripts/predict.py

```python
"""Run inference on a single coconut tap WAV file using Keras or TFLite and its declared frontend."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from coco.config import PipelineConfig
from coco.export_tflite import run_tflite_inference
from coco.inference_input import prepare_model_input


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Predict coconut maturity from a WAV recording."
    )
    parser.add_argument("wav_path", type=str, help="Path to input WAV file.")
    parser.add_argument("--config", type=str, default=None)
    parser.add_argument(
        "--model", type=str, default="artifacts/ensemble/model_int8.tflite"
    )
    args = parser.parse_args()

    model_path = Path(args.model)
    config_path = (
        Path(args.config) if args.config else model_path.parent / "config.yaml"
    )
    if not config_path.exists():
        config_path = Path("configs/default.yaml")
    cfg = PipelineConfig.from_yaml(config_path)
    class_names = cfg.class_names()

    X = prepare_model_input(args.wav_path, model_path, cfg)

    model_path = Path(args.model)
    if model_path.suffix == ".tflite":
        probs, latency_ms = run_tflite_inference(model_path, X)
        p = probs[0]
    else:
        import tensorflow as tf

        model = tf.keras.models.load_model(model_path)
        p = model.predict(X, verbose=0)[0]
        latency_ms = 0.0

    if len(p) != len(class_names):
        raise ValueError(
            "Model class count differs from config; provide the matching --config."
        )
    pred_idx = int(np.argmax(p))
    print(
        f"Predicted: {class_names[pred_idx]} (confidence={p[pred_idx]:.3f}, latency={latency_ms:.2f} ms)"
    )
    for idx, cname in enumerate(class_names):
        print(f"  {cname}: {p[idx]:.4f}")


if __name__ == "__main__":
    main()

```

### tests/test_inference_input.py

```python
"""Guard against silently running the portable model through the legacy frontend."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from coco.config import PipelineConfig
from coco.inference_input import prepare_model_input
from coco.portable_frontend import features_from_pcm16


def fixture(tmp_path):
    model = tmp_path / 'candidate.tflite'
    model.write_bytes(b'fixture model identity')
    manifest = {'frontend_id': 'portable-v1',
                'class_names': ['premature', 'mature', 'overmature'],
                'models': {model.name: hashlib.sha256(model.read_bytes()).hexdigest()}}
    (tmp_path / 'model_manifest.json').write_text(json.dumps(manifest))
    pcm = np.zeros(48000, dtype=np.int16)
    pcm[1600:3200] = (12000 * np.exp(-np.arange(1600)/200) *
                      np.sin(np.arange(1600)*.3)).astype(np.int16)
    wav = tmp_path / 'tap.wav'
    sf.write(wav, pcm, 16000, subtype='PCM_16')
    return model, wav, pcm


def test_portable_path_matches_reference_and_checks_model_hash(tmp_path):
    model, wav, pcm = fixture(tmp_path)
    actual = prepare_model_input(wav, model, PipelineConfig())
    expected, _ = features_from_pcm16(pcm)
    np.testing.assert_array_equal(actual[0, ..., 0], expected)
    model.write_bytes(b'wrong model')
    with pytest.raises(ValueError, match='SHA-256'):
        prepare_model_input(wav, model, PipelineConfig())


def test_portable_rejects_wrong_audio_config_and_silence(tmp_path):
    model, wav, pcm = fixture(tmp_path)
    sf.write(wav, pcm, 44100, subtype='PCM_16')
    with pytest.raises(ValueError, match='mono 16 kHz'):
        prepare_model_input(wav, model, PipelineConfig())
    sf.write(wav, np.zeros(48000, np.int16), 16000, subtype='PCM_16')
    with pytest.raises(ValueError, match='No signal'):
        prepare_model_input(wav, model, PipelineConfig())
    cfg = PipelineConfig(); cfg.features.n_mels = 64
    with pytest.raises(ValueError, match='Config differs'):
        prepare_model_input(wav, model, cfg)

```

### Model manifest

```json
{
  "frontend_id": "portable-v1",
  "class_names": [
    "premature",
    "mature",
    "overmature"
  ],
  "models": {
    "model_float32.tflite": "e49050282c7c9d8522b2921dd8cbaf7ca693416e027a49b02505216ff638f96c",
    "cnn_model.keras": "93cd6d328d83b33a6627955caebdfe75c0257818a70c9cb19c6ecdd181a60f96"
  },
  "precision": "float32",
  "status": "research_candidate_not_promoted",
  "selection_report": "../../reports/portable_training/selection_locked.json"
}

```

### Protocol trước test

```json
{
  "candidates": [
    {
      "name": "first_frequency",
      "events": "first",
      "channels": [
        8,
        16,
        32
      ]
    },
    {
      "name": "multi_frequency",
      "events": "multi",
      "channels": [
        8,
        16,
        32
      ]
    },
    {
      "name": "multi_wider",
      "events": "multi",
      "channels": [
        16,
        24,
        32
      ]
    }
  ],
  "selection": "mean 3-fold development fruit macro-F1 on first portable-v1 window from each of three recordings; tie: mean fruit cross entropy",
  "primary_inference_frontend": "portable-v1 first-event; matches existing chip implementation",
  "extra_event_use": "training only, plus exploratory multi-event test report after lock",
  "augmentation": "four copies, train fold only; shift/noise/gain then peak-normalize; white noise only",
  "weighting": "equal total weight per fruit within class; equal class total weight",
  "folds": 3,
  "fold_seed": 42,
  "training_seed": 42,
  "max_epochs": 80,
  "patience": 14,
  "refit_seeds": [
    42,
    17,
    73
  ],
  "refit_epochs": "median best epoch of selected candidate across folds",
  "old_test_fruits": [
    "CAL-001",
    "CAL-009",
    "CAL-021",
    "CAL-023",
    "CAL-028",
    "CAL-031",
    "CAL-046",
    "CAL-056",
    "CAL-059",
    "CAL-077",
    "CAL-080",
    "CAL-087",
    "CAL-090",
    "CAL-100",
    "CAL-104",
    "CAL-114",
    "CAL-116",
    "CAL-125"
  ],
  "no_int8": true,
  "no_new_microphone_data": true,
  "historical_test_reused": true,
  "duplicate_grouping": {
    "connected_by_identical_wav_sha256": [
      {
        "fruits": [
          "CAL-040",
          "CAL-041"
        ],
        "sha256": "f286c2969586321edf6c056ed221d88511489e099ce85182a794fd71e26426f0"
      }
    ],
    "independent_split_groups": 108
  }
}

```
