# CoCo — nghiên cứu tăng độ ổn định, 12/12/2026

Branch: `research/robust-float32-20261212`. Nền trước nghiên cứu: `31be40e`. Cấu hình/model selection đã khóa ở commit **e5f8f5f** trước khi train bản cuối và mở test lịch sử. Commit bàn giao cuối xem `DELIVERY.json` trong ZIP hoặc `git log -1` của branch. Mọi train/evaluation/build chạy trên Windows/WSL `/home/billy/CoCo` với RTX3070; Mac chỉ đồng bộ và giao tiếp USB.

## Kết quả cần hiểu đúng

**Có cải thiện development và benchmark chịu nhiễu, nhưng chưa có cải thiện accuracy tổng trên test lịch sử.** Không thay baseline thành model mới. Bản mới giữ làm ứng viên nghiên cứu có kiểm chứng số học/chip, chưa nghiệm thu ngoài thực tế.

- Đã so15 cấu hình gốc và3 biến thể ensemble trên3 fold theo trái/nhóm hash. Cấu hình chọn: ensemble3CNN32kHz,64×10 log-mel/100ms, seed42/17/73,14epoch refit,34.713 tham số.
- Cùng protocol có inner early stopping: CNN đối chứng16kHz đạt mean fruit macro-F1 **0,5726 sạch /0,5610 trộn nhiễu**; ứng viên chọn đạt **0.7381 /0.6777**. Đây là điểm lựa chọn từ development, chưa phải xác nhận độc lập.
- Test lịch sử18 trái: mới **14/18=77,78%**, ngang baseline gốc; mature **3/5** so với2/5; premature **0/1** so với1/1. Macro-F1 mới **0,4933**, thấp hơn baseline gốc **0,6822**. Không gọi đây là model tốt hơn toàn diện.
- Nếu áp chính sách từ chối đã chọn bằng OOF:12/18 trái được trả kết quả, **11/12 đúng**,6/18 cần đo lại. Coverage **66,67%**, không phải accuracy91,67% trên mọi trái. CAL-028 vẫn sai với score cao; chính sách chưa được hiệu chuẩn cho micro đích.
- Thêm320 âm thanh môi trường thật; **không tìm được tập trái mới có nhãn3 lớp/provenance phù hợp để nhập**. Khôi phục44,1kHz và tách nhiều frame vẫn là cùng127 trái, không phải tăng số trái độc lập.
- Model chạy float32 trên ESP32-S3 thật,54/54 nhãn tham chiếu khớp qua3reset của firmware cuối. Max score error **7.15e-07**; chưa có micro/gõ tay thật trong phép đo này.

## Dữ liệu bổ sung và provenance

[Caladcad/Mendeley](https://data.mendeley.com/datasets/hxh8kd3snj/1) hiện cung cấp workbook của127 trái/381 WAV phân phối. Giữ nguyên tập cũ: development109fruit IDs/327WAV, test18/54. Có8 trái premature,36mature,83overmature. Hai ID không có trong workbook làCAL-067/CAL-086, không tự bổ sung hay gán nhãn.

Khôi phục native44,1kHz từ cùng workbook SHA`629fbc02a8ffac1a40222a2c6a536a1e4a51e812fe9defaaed93417e6c151971`; không thể lấy lại dải8–15kHz bằng cách upsample WAV16kHz cũ. Giữ các bản ghi ngắn theo nguồn, không pad thành3s rồi gọi là dữ liệu mới. Metadata tuổi/nước/cơm minh họa không dùng làm feature/ground truth.

Tải320 WAV thuộc8 loại từ [ESC-50](https://github.com/karolpiczak/ESC-50), pinned revision33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6: rain,wind,chirping_birds,insects,vacuum_cleaner,engine,washing_machine,water_drops.256file fold1–4 dành cho train augmentation;64file fold5 dành cho development stress. Không giao original source recording giữa hai bên. URL/hash/role từngfile tại noise_provenance.json; upstream licenseCC BY-NC4.0 được giữ cùng raw noise ngoàiGit. Đây là thêm **noise data**, không thêm nhãn trưởng thành dừa.

Đã tìm thêm trên Mendeley/Zenodo/Kaggle/GitHub. Các nguồn chỉ lặp lại Caladcad, ảnh/hoá học/roasted coconut, nhãn không tương thích hoặc thiếu WAV/fruit-group provenance không được nhập. Không tự gửi tin/liên hệ tác giả. Xem SOURCES.md.

## Protocol và các giới hạn thống kê

- CAL-040/CAL-041 có chung một WAV byte-identical. Luôn nối thành cùng nhóm:109fruit IDs nhưng108 nhóm split chống trùng. Dùng lại đúng3fold trong reports/portable_training/folds.json; inner validation20% lấy trong outer train, stratified theo nhóm, seed73+fold. Scaler/normalization/class weights/noise augmentation chỉ fit từ train.
- Chọn epoch trên **inner validation**, refit toàn outer train ở epoch đó rồi chấm outer validation. Không early-stop trên outer fold. Closed-form linear/prototype classifiers dùng siêu tham số cố định trước khi chấm.
- Dùng ngoài-fold để chọn trong nhiều cấu hình/aggregation; điểm chiến thắng vẫn có selection bias. Không gọi đây là outer nested estimate hoàn toàn độc lập. Test18 trái đã được tái sử dụng trong lịch sử, không dùng để dò lại trong lượt này; chưa có confirmation mới.
- Primary rank=0,7×macro-F1 sạch+0,3×macro-F1 stress15dB theo trái. Mean3fold dùng để xếp hạng; pooled109-fruit confusion chỉ để mô tả. Không đánh đồng macro-F1 với accuracy.
- Không làm thêm model search sau khi xem test. Source additions sau evaluation chỉ là packaging, kiểm parity, và fail-closed DSP guards, không đổi trọng số/hyperparameter/threshold từ test.

## Thí nghiệm đã hoàn tất

CLAP dùng audio encoder đóng băng từ [checkpoint chính thức](https://huggingface.co/laion/larger_clap_general), revisionada0c23a36c4e8582805bb38fec3905903f18b41;68.611.864 audio parameters trên Windows, không giả là vừaESP32. Thử linear/RBF/regularized MLP, cả200ms event và100ms frame/zero-padding. Hướng đa frame lấy cảm hứng từ [nghiên cứu2026](https://www.mdpi.com/2624-7402/8/9/395), nhưng hop, normalization, split và protocol khác; không tái lập hay mượn điểm93% của paper.

Teacher không vượt ứng viên student ở primary robustness score nên gate distillation **không đạt**, không train student bằng teacher kém hơn chỉ để có tên distillation. Code gated distillation đã chuẩn bị nhưng lượt này không thực thi fit distillation. Xem distillation_status.json.

Các phổ pooled, high-resolution FFT4096/resonance và compact class-prototype RBF cũng được thử, không thắng. Ensemble của CNN200ms không cải thiện đều; chỉ ensemble100ms là lựa chọn cuối. Các kết quả thất bại vẫn được lưu.

| Cấu hình (aggregation tốt nhất theo development) | Gộp | Mean clean fruit F1 | Mean noise fruit F1 | Rank score |
| --- | --- | --- | --- | --- |
| paper_cnn32_robust_ensemble | ridge_mean | 0.7381 | 0.6777 | 0.7200 |
| paper_cnn32_robust | ridge_mean | 0.6613 | 0.6590 | 0.6606 |
| paper_clap_linear | vote | 0.7062 | 0.5228 | 0.6512 |
| cnn16_robust | vote | 0.6171 | 0.6154 | 0.6165 |
| cnn32_robust | ridge_mean | 0.5904 | 0.5995 | 0.5931 |
| cnn32_robust_ensemble | vote | 0.5682 | 0.6074 | 0.5800 |
| cnn16_clean | ridge_mean | 0.5726 | 0.5610 | 0.5691 |
| paper_clap_focal | ridge_mean | 0.6212 | 0.4412 | 0.5672 |
| cnn16_robust_ensemble | ridge_mean | 0.5839 | 0.5182 | 0.5642 |
| spectrum_linear | ridge_mean | 0.5859 | 0.4817 | 0.5546 |
| clap_linear | ridge_mean | 0.6106 | 0.4183 | 0.5529 |
| spectrum_rbf | ridge_mean | 0.6102 | 0.3869 | 0.5432 |
| clap_rbf | vote | 0.5521 | 0.4669 | 0.5266 |
| clap_mlp | vote | 0.5590 | 0.4378 | 0.5226 |
| resonance_robust_rbf_centers | vote | 0.4908 | 0.4801 | 0.4876 |
| resonance_rbf_centers | vote | 0.4863 | 0.4120 | 0.4640 |
| resonance_linear | ridge_mean | 0.4705 | 0.4409 | 0.4616 |
| spectrum_mlp | ridge_mean | 0.3842 | 0.1685 | 0.3195 |

Bảng trên chọn aggregation theo development; chi tiết mọi36 combination/fold/seed/history/OOF tại all_development_ranking.json và *_fold*.json/.npz. Không dùng bảng này như bằng chứng95% ngoài thực tế.

## Model và frontend được khóa

Model:3CNN frequency-preserving, channels16/24/32, dropout0,3, input normalization tính từ train; cross-entropy label smoothing0,03. Refit14epoch trên109fruit IDs, seed42/17/73, trung bình xác suất3model. Cả inference input/weights/output float32; tensor int32 chỉ cho shape/index. Không có int8/uint8/int16 inference tensors. PCM16/WAV containers và zlib bytes không phải lượng tử hóa model.

Frontend **robust-highband-frame-v2**:

1. WAV native≥32kHz; study nguồn44,1kHz. Chia frame100ms/hop25ms, tổng năng lượng5–15kHz với Hann và FFT theo native frame; giữ frame trên percentile90% trong từng recording, fallback mạnh nhất nếu cần. Frame chồng lấn, **không phải các tiếng gõ độc lập đã xác nhận**.
2. Resample frame sang32kHz, causal highpass80Hz bậc4/float32, zero-state theo frame; peak-normalize.
3. Log-mel64×10: FFT1024, periodicHann800 zero-pad giữa FFT, hop320, Slaney64mel80–15000Hz, center=True constant zero padding, natural log(power+1e-6), giữ10frame đầu.
4. Mean probability trong mỗi recording rồi mean các recording của cùng trái (ridge_mean); không trộn fruit ID.

Development tạo3.804 frame100ms so với1.376 sự kiện200ms trong study đầu. Test tạo618 frame từ54recording/18trái. Các con số này không tăng số trái độc lập và không chứng minh accuracy5–7 tiếng gõ tay.

Train robust augmentation chỉ trên train:2view thêm, thời gian±10ms, noise thực15–35dB, smooth EQ±4dB/8anchor, gain±6dB rồi clipping/peaknorm. Không pitch-shift để tránh tự thay đổi cộng hưởng liên quan nhãn. Stress15dB được thêm sau chọn cửa sổ với các nguồn noise tách biệt; đây là **classifier corruption benchmark**, không phải đo detector/capture dưới nhiễu thực hoặc tiếng gõ qua micro.

## So sánh test lịch sử sau khi khóa

| Pipeline | Đúng trái | Fruit macro-F1 | Mature recall | Premature recall |
| --- | --- | --- | --- | --- |
| Baseline đầy đủfloat32/frontend gốc |14/18(77,78%)|0,6822|2/5|1/1|
| Baseline cũ/frontend portable-v1 |13/18(72,22%)|0,4415|2/5|0/1|
| Lượt retrain portable trước |12/18(66,67%)|0,3654|1/5|0/1|
| Ứng viên robustness mới |14/18(77,78%)|0,4933|3/5|0/1|
| Ứng viên mới/stress15dB tổng hợp |14/18(77,78%)|0,4933|3/5|0/1|

Không so tap accuracy54bản ghi với accuracy618frame như cùng đơn vị. Test matrix mới hàng thật/cột dự đoán theo premature,mature,overmature: `[[0,1,0],[0,3,2],[0,1,11]]`. Confidence interval Wilson95%:14/18 **54.8–91.0%**; mature3/5 **23.1–88.2%**. Mẫu ít nên không kết luận hơn/kém ổn định bằng một trái thay đổi.

| Trái | Nhãn thật | Dự đoán mới | Chính sách OOF |
| --- | --- | --- | --- |
| CAL-001 | premature | mature | đo lại |
| CAL-009 | mature | mature | đo lại |
| CAL-021 | mature | mature | trả kết quả thử nghiệm |
| CAL-023 | mature | overmature | đo lại |
| CAL-028 | mature | overmature | trả kết quả thử nghiệm |
| CAL-031 | mature | mature | đo lại |
| CAL-046 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-056 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-059 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-077 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-080 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-087 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-090 | overmature | mature | đo lại |
| CAL-100 | overmature | overmature | đo lại |
| CAL-104 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-114 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-116 | overmature | overmature | trả kết quả thử nghiệm |
| CAL-125 | overmature | overmature | trả kết quả thử nghiệm |

## Hiệu chỉnh và quyền từ chối

Temperature=0.562993, fit NLL trên selected OOF fruit probabilities. Grid threshold0,5/0,6/0,7/0,8/0,9; chọn coverage cao nhất với empirical error≤10%, ít nhất30trái accepted và có ít nhất1trái mỗi lớp. Threshold cuối0,8: OOF63/109accepted,5sai. Đây vẫn có selection/calibration bias, chưa phải calibration độc lập.

Test:12/18accepted,1sai,6đo lại; conditional accuracy11/12=91,67%, Wilson95% **64.6–98.5%**. Không xem6trái từ chối là đúng. Không có trái premature nào được accepted trong test này; không quảng cáo91,67% như chất lượng chung cho3lớp. CAL-028mature vẫn bị nhận overmature với calibrated score~0,974. Bởi vậy policy chỉ là thử nghiệm, không tự bật trên sản phẩm.

## Đóng gói và kiểm số học

- TFLite float32 **152,208byte**; losslesszlib **130,855byte**; số tham số**34,713**.
- Model SHA-256: `bf0aadc4efa6ff1d9eb72d292c629237e4e8ba63399bbd04fdb1f7b44194e743`.
- Giải nén roundtrip khớp byte. Keras/TFLite reference trên54development vectors: max scoreerror **3.27825546e-07**.
- CLI frontend khớp bit618feature từ54WAV test đã đóng băng. TFLite default/ref maxerror **4.76837158e-07**, nhãn khớp; đây là parity, không mở test để chọn model lần nữa.
- 12test inference_input/preprocessing/features/split/robust_research và3test robust_frontend đều qua trênWSL. DSP native54frame maxfeatureerror8,67844e-5; regression guardNaN red-before/green-after, silence/null guards qua. Không trả nhãn nếuDSP/Invoke/output không hữu hạn lỗi.
- Model/config/checkpoint baseline không đổi. Checkpoint.keras, rawWAV, rawPCMfixture, fullflash/appbackup không commitGit. hardware_features.npz chỉ chứa feature/probability; rawPCM verification lưu ngoàiGit và tái tạo từ workbook khi cần.

## Đo trên ESP32-S3 thật

ChipMACa4:cb:8f:e4:78:c8/rev0,2,16MiBflash,8MiBOPIPSRAM,240MHz. Host đã kiểm lạichip/flash và bảng partition app0offset0x10000/size4MiB; full16MiB backup cũ đúng hash và đọc mới4MiBapp0 trước ghi. Chỉ flash app0, không đổi bootloader/partition/NVS/PCM partition. Source/buildWindowsArduino3.3.10, QIO/OPIPSRAM/CPU240, extra flag-ffp-contract=off. TFLM là prebuiltSDK; không tự khẳng định đã rebuild thư viện với cờ khác.

Firmware kiểm chứng chứa54 cửa sổ100ms đã cắt/lọc/chuẩn hóa từ54WAV khác nhau; chip tự tínhFFT/logmel rồiInvoke. **Chưa port detector/highpass/raw-session v2 vàoC++**; đây là tầng cutPCM→logmel→model, không phải fullI2S hoặc end-to-end gõ tay. Firmware baseline fullconfig cũ được khôi phục cuối lượt; user đã bỏ phần hỏi/thu micro trong lượt này.

| Hạng mục | Đo/ghi nhận |
| --- | --- |
| Firmware kiểm chứng cuối |1,557,024byte; SHA`cb69cdda7d4de18d73c3d462cecd815a17c2826aa0d85d8abcd4cae7bac9f3b4`|
| Headroom slot4MiB |2,637,280byte; binary cóPCMfixtures, không đại diện app production khôngfixture|
| Vị trí model/arena |PSRAM/PSRAM|
| Arena |reserve256KiB, thực dùng61,436byte|
| DSPwork |10.244byte; feature640float=2.560byte|
| Heap còn |internal347,404byte; PSRAM7,946,976byte|
| Stackfree high-water |4584SDKunits (byte trêncoreS3 này)|
|3reset/numerical parity |54/54mỗireset; scoreerror≤7.15e-07; featureerror≤8.6784e-05|
| DSPmedian |68.057ms/cửa sổ|
| Invokemedian |278.613ms; p95278.627ms|
| Faultguards |silence,NaN,null bị từ chối trướcInvoke|
| Finalboard |baseline model44f73065… đã khôi phục và bootREADY verified|

Chi phí cộng từmedian cho5/7 **candidate frame** khoảng1.733/2.427s, chưa gồm thu âm/detect/gộp/USB. Đây là phép tính từmedian, không phải timing hoặc accuracy5–7gõ thật; một tiếng gõ có thể tạo nhiều frame. Cache7feature640float cần17.920byte phần dữ liệu, nhưng FruitSession cũ cố định800feature; không thay model mới vào firmware cũ như thể tương thích.

Chi tiết/log thô, hash và reset tại hardware/,hardware_summary.json,firmware-build.json,SHA256SUMS. Fullbackup16MiB SHA`b9a8afd33f8d78d1fcad77a7eebf8bdc247314cc4bdf785427587f26424c441e`; app0backup4MiB SHA`2f5fa653980f7e3a74c8f7b1646ee4e280e3121031a7bb1badbdb145fe4db843` giữ ngoàiGit. Không đưa backup chứa trạng thái thiết bị vào gói bàn giao.

## Dùng và tái lập

Model mới có frontend riêng, không dùngpreprocess_file legacy hoặcportable-v1. CLI từ chối16kHz thay vì âm thầm upsample và giả có băng15kHz. Chạy trênWindows/WSL, WAV cùng1trái:

```bash
.venv/bin/python scripts/predict_robust.py data/external/caladcad_native/raw/CAL-021/1_condenser.wav data/external/caladcad_native/raw/CAL-021/2_condenser.wav data/external/caladcad_native/raw/CAL-021/3_condenser.wav
```

Đầu ra có candidate_frames,confirmed_physical_taps=null,target_microphone_calibrated=false,quality_flags vàaccepted_experimental/uncertain. Không tự coi modelscore làgroundtruth.

Tái train một runmới cần sao lưu output cũ và dùng thư mục/checkout mới; không ghi đè kết quả đã khóa. Môi trường TF vàTorch tách biệt, requirements*.txt ghi phiên bản. Thứ tự trên bộdevelopment:

```bash
.venv/bin/python scripts/acquire_robust_noise.py
.venv/bin/python scripts/prepare_robust_audio.py development
# Torch env: download pinnedCLAP snapshot, lưu đường dẫn vào CACHE/clap_snapshot.txt
/home/billy/CoCo-training-envs/clap/bin/python scripts/cache_clap_embeddings.py development
.venv/bin/python scripts/research_robust_models.py
.venv/bin/python scripts/prepare_frame_study.py development
/home/billy/CoCo-training-envs/clap/bin/python scripts/cache_clap_embeddings.py paper_development
.venv/bin/python scripts/run_frame_study.py
.venv/bin/python scripts/research_resonance.py
.venv/bin/python scripts/ensemble_robust_oof.py cnn16_robust cnn32_robust paper_cnn32_robust
.venv/bin/python scripts/select_robust_candidate.py --preliminary
.venv/bin/python scripts/distill_robust_candidate.py
.venv/bin/python scripts/select_robust_candidate.py
.venv/bin/python scripts/export_robust_candidate.py
# Chỉ sau khi khóa, một lần cho nghiên cứu này:
.venv/bin/python scripts/prepare_frame_study.py test
.venv/bin/python scripts/evaluate_robust_holdout.py
```

Tái tạoDSP/chip từ artifact đã khóa không cần chọn lại hoặc tính lại accuracy:

```bash
.venv/bin/python scripts/export_robust_firmware.py
g++ -std=c++17 -O2 -ffp-contract=off -Ifirmware/esp32s3_robust tests/firmware/robust_dsp_test.cpp firmware/esp32s3_robust/assets.cpp -o /tmp/robust_dsp
/tmp/robust_dsp /home/billy/CoCo-training-cache/robust-20261212/native_dsp_vectors.bin
# powershell: firmware/esp32s3_robust/build-windows.ps1
```

Generator đọc data/cutfixtures ngoàiGit; nếu cache mất, tái tạo từnativeWAV và hardware_source_manifest.json rồi kiểm feature khớp artifact. Chỉ flash sau kiểmMAC/backup/partition, không ghi bừa boot/table. Firmware bench vàsourcegenerator có trongZIP/sourcebranch; PCMfixture vàbinary bench giữ ngoàiGit.

## Kết luận triển khai

Giữ baseline gốc là lựa chọn hiện tại vì macro-F1/testpremature của ứng viên mới chưa tốt hơn. Những cải thiện có bằng chứng là development evaluation nghiêm hơn, augmentationnoise, mature recall trong test và một ứng viên float32 chạy vừa chip. Chưa có bằng chứng đạt95% hoặc robust với5–7gõ tay trên micro thực. MANUAL_COLLECTION.md lưu protocol cho lần có dữ liệu đích; lượt này không tiếp tục hỏi hay thu micro. Không tự tăng dữ liệu bằng nhãn dự đoán, không tự sinh thêm trái, không chạy thêm search theo test cũ.


# Phụ lục source cho AI đọc trong một file

Đây là report + toàn bộ code liên quan trực tiếp các thí nghiệm mới và các helper model/data dùng chung. Source đầy đủ được Git theo dõi nằm trong ZIP/branch; trọng số, bảng DSP sinh tự động và log lớn để trong ZIP, không nhúng hàng triệu số vào Markdown. Các pipeline lịch sử/web không thuộc thay đổi nghiên cứu này.

## scripts/acquire_robust_noise.py

```python
"""Download a pinned, group-disjoint ESC50 noise subset; no maturity labels added."""
import csv,hashlib,io,json,urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
REV='33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6'
BASE=f'https://raw.githubusercontent.com/karolpiczak/ESC-50/{REV}/'
ROOT=Path('data/external/robust_noise');ROOT.mkdir(parents=True,exist_ok=True)
CATS={'rain','wind','chirping_birds','insects','vacuum_cleaner','engine','washing_machine','water_drops'}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CoCoResearch/1.0'}),timeout=60).read()
metadata=get(BASE+'meta/esc50.csv');(ROOT/'esc50.csv').write_bytes(metadata)
rows=[r for r in csv.DictReader(io.StringIO(metadata.decode())) if r['category'] in CATS]
# Include all available takes; upstream splits group takes by original source recording.
assert not ({r['src_file'] for r in rows if int(r['fold'])<5}&{r['src_file'] for r in rows if int(r['fold'])==5})
def fetch(r):
    path=ROOT/r['filename'];url=BASE+'audio/'+r['filename']
    if not path.exists():path.write_bytes(get(url))
    return {**r,'path':str(path),'url':url,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'role':'stress_only' if int(r['fold'])==5 else 'training_noise'}
with ThreadPoolExecutor(6) as pool:out=list(pool.map(fetch,rows))
(ROOT/'LICENSE').write_bytes(get(BASE+'LICENSE'))
Path('reports/robust_research/noise_provenance.json').write_text(json.dumps({'repo':'https://github.com/karolpiczak/ESC-50','revision':REV,'categories':sorted(CATS),'recordings':out},indent=2)+'\n')
print('NOISE',len(out),'train',sum(r['role']=='training_noise' for r in out),'stress',sum(r['role']=='stress_only' for r in out),flush=True)

```

## scripts/download_robust_teacher.py

```python
"""Run in the isolated Torch environment to fetch the pinned frozen teacher."""
from pathlib import Path
from huggingface_hub import snapshot_download
CACHE=Path('/home/billy/CoCo-training-cache/robust-20261212');CACHE.mkdir(parents=True,exist_ok=True)
p=snapshot_download('laion/larger_clap_general',revision='ada0c23a36c4e8582805bb38fec3905903f18b41',allow_patterns=['config.json','preprocessor_config.json','pytorch_model.bin','README.md'])
(CACHE/'clap_snapshot.txt').write_text(p)
print('SNAPSHOT',p)

```

## scripts/prepare_robust_audio.py

```python
"""Recover native bandwidth and cache development-only candidate events/features."""
from __future__ import annotations
import hashlib,json,sys
from pathlib import Path
import numpy as np,pandas as pd,soundfile as sf,librosa
from scipy.signal import butter,sosfilt,find_peaks,resample_poly
from coco.config import PipelineConfig
from coco.datasets import discover_dataset,group_stratified_split
from coco.data_sources import parse_caladcad_xlsx_to_raw
from coco.preprocessing import normalize_amplitude,extract_tap_window

CACHE=Path('/home/billy/CoCo-training-cache/robust-20261212');REP=Path('reports/robust_research')
NATIVE=Path('data/external/caladcad_native');SEED=20261212

def norm(x):return normalize_amplitude(np.asarray(x,np.float32))
def event_offsets(x,sr=16000):
    """Label-free fixed detector: 2..7kHz RMS5ms/hop1ms, peak separation120ms."""
    z=sosfilt(butter(3,[2000,7000],btype='bandpass',fs=sr,output='sos').astype(np.float32),x).astype(np.float32)
    n=80;hop=16
    rms=np.sqrt(np.maximum(np.convolve(z*z,np.ones(n,np.float32)/n,mode='valid')[::hop],0)+1e-12)
    peaks,prop=find_peaks(rms,height=.25*float(rms.max()),prominence=.1*float(rms.max()),distance=120)
    if len(peaks)==0:peaks=np.array([int(rms.argmax())])
    if len(peaks)>7:peaks=peaks[np.argsort(rms[peaks])[-7:]]
    offsets=[]
    for p in sorted(peaks):
        q=int(p);floor=.2*rms[p]
        while q>max(0,p-30) and rms[q-1]>=floor:q-=1
        offsets.append(int(q*hop))
    return offsets

def cut(x,onset,sr):
    pre=round(.01*sr);size=round(.2*sr);start=onset-pre
    left=max(0,-start);start=max(0,start);out=np.zeros(size,np.float32)
    take=min(size-left,len(x)-start)
    if take>0:out[left:left+take]=x[start:start+take]
    return norm(out)

def feature(w,sr):
    nmel=40 if sr==16000 else 64;nfft=512 if sr==16000 else 1024
    m=librosa.feature.melspectrogram(y=w,sr=sr,n_fft=nfft,hop_length=sr//100,win_length=sr//40,n_mels=nmel,fmin=80,fmax=8000 if sr==16000 else 15000,power=2.0,center=True,pad_mode='constant')
    return np.log(m+np.float32(1e-6))[:,:round(len(w)*100/sr)].astype(np.float32)

def noise_bank(role,sr):
    rows=json.loads((REP/'noise_provenance.json').read_text())['recordings'];out=[]
    for r in rows:
        if r['role']==role:
            x,fs=sf.read(r['path'],dtype='float32');x=resample_poly(x,sr,fs).astype(np.float32);out.append(x)
    return out

def mix_noise(w,noise,snr,rng):
    at=int(rng.integers(0,max(1,len(noise)-len(w)+1)));n=noise[at:at+len(w)]
    if len(n)<len(w):n=np.resize(n,len(w))
    scale=np.sqrt(np.mean(w*w)+1e-12)/(np.sqrt(np.mean(n*n)+1e-12)*10**(snr/20))
    return norm(w+n*scale)

def prepare(split='development'):
    CACHE.mkdir(exist_ok=True,parents=True);NATIVE.mkdir(exist_ok=True,parents=True)
    manifest_native=NATIVE/'metadata.csv'
    if not manifest_native.exists():
        source=Path('/mnt/c/Users/Billy/CoCo-source-audit.xlsx')
        assert hashlib.sha256(source.read_bytes()).hexdigest()=='629fbc02a8ffac1a40222a2c6a536a1e4a51e812fe9defaaed93417e6c151971'
        print('RESTORE_NATIVE_BEGIN',flush=True)
        parse_caladcad_xlsx_to_raw(source,NATIVE/'raw',manifest_native,target_sr=44100)
        print('RESTORE_NATIVE_DONE',flush=True)
    cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml');tr,va,te=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
    frame=pd.concat([tr,va],ignore_index=True) if split=='development' else te
    native=pd.read_csv(manifest_native);assert set(frame.coconut_id)<=set(native.coconut_id)
    ns=noise_bank('stress_only',48000);manifest=[];W16=[];W32=[];W48=[];Y=[];F=[];RID=[]
    for r in frame.itertuples():
        source=NATIVE/'raw'/r.coconut_id/Path(r.filepath).name
        a,fs=sf.read(source,dtype='float32');assert fs==44100
        a16=resample_poly(a,160,441).astype(np.float32);offsets=event_offsets(a16)
        a32=resample_poly(a,320,441).astype(np.float32);a48=resample_poly(a,160,147).astype(np.float32)
        for j,t in enumerate(offsets):
            waves=[]
            for s,b in [(16000,a16),(32000,a32),(48000,a48)]:
                z=sosfilt(butter(4,80,fs=s,btype='highpass',output='sos').astype(np.float32),b).astype(np.float32)
                waves.append(cut(z,round(t*s/16000),s))
            W16.append(waves[0]);W32.append(waves[1]);W48.append(waves[2]);Y.append(int(r.label));F.append(r.coconut_id);RID.append(Path(r.filepath).name)
            manifest.append({'fruit':r.coconut_id,'label':int(r.label),'ridge':Path(r.filepath).name,'event':j,'offset_16k':t,'native_source':str(source),'original_16k_source':str(r.filepath)})
    w16=np.array(W16);w32=np.array(W32);w48=np.array(W48);noisy=[]
    rng=np.random.default_rng(SEED)
    for w in w48:
        noise=ns[int(rng.integers(len(ns)))];noisy.append(mix_noise(w,noise,15,rng))
    noisy=np.array(noisy)
    noisy16=np.array([resample_poly(x,1,3).astype(np.float32) for x in noisy]);noisy32=np.array([resample_poly(x,2,3).astype(np.float32) for x in noisy])
    for name,w,s in [('mel16',w16,16000),('mel32',w32,32000),('noise16',noisy16,16000),('noise32',noisy32,32000)]:
        out=np.stack([feature(x,s) for x in w])[...,None];np.save(CACHE/f'{split}_{name}.npy',out);print('FEATURES',split,name,out.shape,flush=True)
    np.savez_compressed(CACHE/f'{split}_events.npz',waves16=w16,waves32=w32,waves48=w48,noisy48=noisy,labels=np.array(Y),fruits=np.array(F),ridges=np.array(RID))
    (REP/f'{split}_events.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('EVENTS_DONE',split,len(Y),'fruits',len(set(F)),flush=True)
if __name__=='__main__':prepare(sys.argv[1] if len(sys.argv)>1 else 'development')

```

## scripts/cache_clap_embeddings.py

```python
"""Frozen audio-only CLAP embeddings. Run in isolated Torch env, not the TF env."""
from pathlib import Path
import json,hashlib,time,sys
import numpy as np
import torch
from transformers import ClapAudioModelWithProjection,ClapFeatureExtractor
CACHE=Path('/home/billy/CoCo-training-cache/robust-20261212');REP=Path('reports/robust_research')
split=sys.argv[1] if len(sys.argv)>1 else 'development'
assert torch.cuda.is_available()
torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
torch.manual_seed(42);np.random.seed(42)
snapshot=CACHE.joinpath('clap_snapshot.txt').read_text().strip()
processor=ClapFeatureExtractor.from_pretrained(snapshot,local_files_only=True)
model=ClapAudioModelWithProjection.from_pretrained(snapshot,local_files_only=True,torch_dtype=torch.float32,use_safetensors=False).eval().to('cuda')
for p in model.parameters():p.requires_grad_(False)
print('MODEL_READY',sum(p.numel() for p in model.parameters()),flush=True)
a=np.load(CACHE/f'{split}_events.npz');start=time.time()
for name,key in [('clean','waves48'),('noise','noisy48')]:
    path=CACHE/f'{split}_clap_{name}.npy'
    if path.exists():continue
    waves=a[key];out=[]
    for i in range(0,len(waves),4):
        inputs=processor([w for w in waves[i:i+4]],sampling_rate=48000,padding='pad',return_tensors='pt')
        inputs={k:v.to('cuda') for k,v in inputs.items()}
        with torch.inference_mode():
            y=model(**inputs).audio_embeds
            y=torch.nn.functional.normalize(y,dim=-1)
        out.extend(y.cpu().float().numpy())
        if i%100==0:print('EMBED',split,name,i,'/',len(waves),'seconds',round(time.time()-start,1),flush=True)
    out=np.array(out,np.float32);assert out.shape==(len(waves),512) and np.isfinite(out).all()
    np.save(path,out);print('CACHE_DONE',split,name,out.shape,flush=True)
record={'repository':'laion/larger_clap_general','revision':'ada0c23a36c4e8582805bb38fec3905903f18b41','model_sha256':hashlib.sha256(Path(snapshot,'pytorch_model.bin').read_bytes()).hexdigest(),'audio_parameters':sum(p.numel() for p in model.parameters()),'dtype':'float32','torch':torch.__version__,'gpu':torch.cuda.get_device_name(0),'batch_size':4,'padding':'pad','seconds':time.time()-start,'events':len(a['labels']),'split':split,'no_trainable_encoder':True}
(REP/f'{split}_clap_provenance.json').write_text(json.dumps(record,indent=2)+'\n')

```

## scripts/research_robust_models.py

```python
"""Inner-stopped, grouped outer development comparison; NEVER evaluates old test."""
from __future__ import annotations
import os,json,time,gc,sys
from pathlib import Path
import numpy as np,pandas as pd
import tensorflow as tf
from scipy.special import softmax
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.metrics import f1_score,balanced_accuracy_score,confusion_matrix
from coco.models.cnn import build_small_cnn
from prepare_robust_audio import CACHE,REP,feature,noise_bank,mix_noise,norm

OUT=Path('artifacts/robust_research');SCRATCH=CACHE/'models';SCRATCH.mkdir(exist_ok=True)
CONFIGS=[
 {'name':'clap_linear','repr':'clap','model':'linear','C':1.0},
 {'name':'clap_rbf','repr':'clap','model':'rbf','C':3.0},
 {'name':'clap_mlp','repr':'clap','model':'mlp','hidden':[128,64]},
 {'name':'spectrum_linear','repr':'spectrum','model':'linear','C':1.0},
 {'name':'spectrum_rbf','repr':'spectrum','model':'rbf','C':3.0},
 {'name':'spectrum_mlp','repr':'spectrum','model':'mlp','hidden':[64,32]},
 {'name':'cnn16_clean','repr':'mel16','model':'cnn','robust':False,'channels':[8,16,32]},
 {'name':'cnn16_robust','repr':'mel16','model':'cnn','robust':True,'channels':[8,16,32]},
 {'name':'cnn32_robust','repr':'mel32','model':'cnn','robust':True,'channels':[16,24,32]},
]

def write(name,x):(REP/name).write_text(json.dumps(x,indent=2,default=str)+'\n')
def fruit_probs(f,r,p):
    ids=np.unique(f);out=[]
    for key in ids:
        ix=f==key
        out.append(np.mean([p[ix&(r==rid)].mean(0) for rid in np.unique(r[ix])],0))
    return ids,np.array(out)
def metric(y,f,r,p):
    ids,fp=fruit_probs(f,r,p);truth=np.array([y[np.flatnonzero(f==key)[0]] for key in ids]);pred=fp.argmax(1)
    return {'fruits':len(ids),'accuracy':float((pred==truth).mean()),'balanced_accuracy':float(balanced_accuracy_score(truth,pred)),'macro_f1':float(f1_score(truth,pred,labels=[0,1,2],average='macro',zero_division=0)),'confusion_matrix':confusion_matrix(truth,pred,labels=[0,1,2]).tolist(),'cross_entropy':float(-np.log(np.clip(fp[np.arange(len(truth)),truth],1e-7,1)).mean())}
def weights(y,f):
    ids=np.unique(f);n={c:sum(y[np.flatnonzero(f==key)[0]]==c for key in ids) for c in range(3)}
    w=np.array([1/(sum(f==key)*n[int(label)]) for key,label in zip(f,y)],np.float32)
    return w*len(w)/w.sum()
def spectrum(x):
    m=x[...,0];mean=m.mean(2);std=m.std(2);parts=np.array_split(np.arange(m.shape[1]),3)
    decay=np.stack([m[:,p,:5].mean((1,2))-m[:,p,-5:].mean((1,2)) for p in parts],1)
    return np.concatenate([mean,std,decay],1).astype(np.float32)

def read_data(split='development'):
    a=np.load(CACHE/f'{split}_events.npz');data={k:a[k] for k in ['labels','fruits','ridges','waves16','waves32']}
    for rep in ['mel16','mel32']:
        data[rep]=np.load(CACHE/f'{split}_{rep}.npy');data[rep+'_noise']=np.load(CACHE/f'{split}_noise{rep[-2:]}.npy')
    data['spectrum']=spectrum(data['mel32']);data['spectrum_noise']=spectrum(data['mel32_noise'])
    if (CACHE/f'{split}_clap_clean.npy').exists():
        data['clap']=np.load(CACHE/f'{split}_clap_clean.npy');data['clap_noise']=np.load(CACHE/f'{split}_clap_noise.npy')
    return data

class Stop(tf.keras.callbacks.Callback):
    def __init__(self,x,y,f,r,patience=16):
        super().__init__();self.x=x;self.y=y;self.f=f;self.r=r;self.patience=patience;self.best=-1;self.ce=1e9;self.epoch=0;self.wait=0;self.best_weights=None;self.history=[]
    def on_epoch_end(self,epoch,logs=None):
        p=self.model.predict(self.x,verbose=0);m=metric(self.y,self.f,self.r,p);self.history.append({'epoch':epoch+1,**m})
        if m['macro_f1']>self.best+1e-7 or (abs(m['macro_f1']-self.best)<1e-7 and m['cross_entropy']<self.ce):
            self.best=m['macro_f1'];self.ce=m['cross_entropy'];self.epoch=epoch+1;self.wait=0;self.best_weights=self.model.get_weights()
        else:self.wait+=1
        if self.wait>=self.patience:self.model.stop_training=True
    def on_train_end(self,logs=None):
        if self.best_weights is not None:self.model.set_weights(self.best_weights)

def augment(data,ix,conf,seed):
    base=data[conf['repr']][ix];y=data['labels'][ix];f=data['fruits'][ix]
    if conf['model']!='cnn':return base,y,f,None
    sr=16000 if conf['repr']=='mel16' else 32000
    waves=data['waves16' if sr==16000 else 'waves32'][ix];rng=np.random.default_rng(seed)
    noises=noise_bank('training_noise',sr) if conf.get('robust') else []
    xx=[base]
    for copy in range(2):
        ww=[]
        for w in waves:
            shift=int(rng.integers(-sr//100,sr//100+1));z=np.roll(w,shift).copy()
            if shift>0:z[:shift]=0
            elif shift<0:z[shift:]=0
            if conf.get('robust'):
                n=noises[int(rng.integers(len(noises)))];z=mix_noise(z,n,float(rng.uniform(15,35)),rng)
                # Smooth EQ simulates microphone response without pitch shifting resonances.
                hz=np.fft.rfft(z);db=np.interp(np.linspace(0,1,len(hz)),np.linspace(0,1,8),rng.uniform(-4,4,8))
                z=np.fft.irfft(hz*10**(db/20),n=len(z)).astype(np.float32)
                z=np.clip(z*10**(float(rng.uniform(-6,6))/20),-1,1)
            else:
                noise=rng.normal(size=len(z)).astype(np.float32);z=mix_noise(z,noise,float(rng.uniform(30,45)),rng)
            ww.append(norm(z))
        xx.append(np.stack([feature(w,sr) for w in ww])[...,None])
    return np.concatenate(xx),np.tile(y,3),np.tile(f,3),len(base)

def new_model(shape,conf,mean,std):
    if conf['model']=='cnn':
        m=build_small_cnn(input_shape=shape,channels=tuple(conf['channels']),head='frequency',dropout_rate=.3,learning_rate=.0007,input_mean=float(mean),input_std=float(std))
    else:
        inp=tf.keras.Input(shape=shape);z=tf.keras.layers.Normalization(mean=mean,variance=std**2)(inp)
        for layer_index,width in enumerate(conf['hidden']):
            z=tf.keras.layers.Dense(width,activation=None if conf.get('batchnorm') else 'relu',kernel_regularizer=tf.keras.regularizers.L2(.001))(z)
            if conf.get('batchnorm'):
                z=tf.keras.layers.BatchNormalization()(z);z=tf.keras.layers.ReLU()(z)
            z=tf.keras.layers.Dropout(conf.get('dropouts',[.3]*len(conf['hidden']))[layer_index])(z)
        m=tf.keras.Model(inp,tf.keras.layers.Dense(3,activation='softmax')(z))
    loss=tf.keras.losses.CategoricalCrossentropy(label_smoothing=.03)
    if conf.get('focal'):
        def loss(y,p):
            p=tf.clip_by_value(p,1e-7,1-1e-7);y=.95*y+.05/3
            return -tf.reduce_sum(y*(1-p)**2*tf.math.log(p),axis=1)
    opt=tf.keras.optimizers.AdamW(.0003,weight_decay=.001) if conf.get('batchnorm') else tf.keras.optimizers.Adam(.0007 if conf['model']=='cnn' else .0003)
    m.compile(optimizer=opt,loss=loss)
    return m

def fit(data,trainix,valix,conf,seed,epochs=None,soft_targets=None):
    tf.keras.backend.clear_session();tf.keras.utils.set_random_seed(seed)
    x,y,f,nbase=augment(data,trainix,conf,seed+111);w=weights(y,f)
    if conf['model'] in ['linear','rbf']:
        sc=StandardScaler().fit(x);z=sc.transform(x)
        if conf['model']=='linear':m=LogisticRegression(C=conf['C'],max_iter=1500,solver='lbfgs')
        else:m=SVC(C=conf['C'],gamma='scale',decision_function_shape='ovr')
        m.fit(z,y,sample_weight=w);return (sc,m),1,[]
    if x.ndim==2:mean=x.mean(0);std=np.maximum(x.std(0),1e-6)
    else:mean=float(x.mean());std=max(float(x.std()),1e-6)
    m=new_model(x.shape[1:],conf,mean,std);target=np.eye(3,dtype=np.float32)[y]
    if soft_targets is not None:
        st=soft_targets[trainix];st=np.tile(st,(3 if nbase is not None else 1,1));target=.5*target+.5*st
    cb=[];stop=None
    if epochs is None:
        stop=Stop(data[conf['repr']][valix],data['labels'][valix],data['fruits'][valix],data['ridges'][valix]);cb=[stop]
    m.fit(x,target,sample_weight=w,batch_size=64,epochs=epochs or 100,callbacks=cb,verbose=0)
    return m,int(epochs or stop.epoch),[] if stop is None else stop.history

def predict(model,x):
    if isinstance(model,tuple):
        sc,m=model
        if hasattr(m,'predict_proba'):return m.predict_proba(sc.transform(x)).astype(np.float32)
        return softmax(m.decision_function(sc.transform(x)),axis=1).astype(np.float32)
    return model.predict(x,batch_size=64,verbose=0)

def splits(data):
    folds=json.loads(Path('reports/portable_training/folds.json').read_text());out=[]
    groups=np.array(['CAL-040' if x=='CAL-041' else x for x in data['fruits']])
    for fold in folds:
        trainset=set(fold['train']);valset=set(fold['validation']);outer=np.isin(data['fruits'],list(trainset));validation=np.isin(data['fruits'],list(valset));ids=np.unique(groups[outer])
        yy=np.array([data['labels'][np.flatnonzero(groups==key)[0]] for key in ids])
        ti,vi=train_test_split(ids,test_size=.2,stratify=yy,random_state=73+fold['fold'])
        innertrain=outer&np.isin(groups,ti);innerval=outer&np.isin(groups,vi)
        assert not set(groups[innertrain])&set(groups[innerval])
        out.append((fold['fold'],np.flatnonzero(innertrain),np.flatnonzero(innerval),np.flatnonzero(outer),np.flatnonzero(validation)))
    write('nested_folds.json',[{'fold':k,'inner_train':sorted(set(data['fruits'][a])),'inner_validation':sorted(set(data['fruits'][b])),'outer_train':sorted(set(data['fruits'][c])),'outer_validation':sorted(set(data['fruits'][d]))} for k,a,b,c,d in out])
    return out

def main():
    gpu=tf.config.list_physical_devices('GPU');assert gpu
    for g in gpu:tf.config.experimental.set_memory_growth(g,True)
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
    data=read_data();folds=splits(data);results=[]
    configs=[c for c in CONFIGS if c['repr'] in data]
    write('candidate_grid.json',configs)
    for conf in configs:
        for fold,ti,vi,oi,ov in folds:
            dest=REP/f"{conf['name']}_fold{fold}.npz"
            if dest.exists():
                results.append(json.loads((REP/f"{conf['name']}_fold{fold}.json").read_text()));continue
            start=time.time();print('INNER',conf['name'],fold,len(ti),len(vi),flush=True)
            model,epoch,hist=fit(data,ti,vi,conf,42)
            write(f"{conf['name']}_fold{fold}_inner_history.json",hist)
            del model;gc.collect();print('OUTER_REFIT',conf['name'],fold,'epochs',epoch,flush=True)
            model,_,_=fit(data,oi,None,conf,42,epochs=epoch)
            p=predict(model,data[conf['repr']][ov]);pn=predict(model,data[conf['repr']+'_noise'][ov])
            clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],pn)
            rec={'candidate':conf['name'],'fold':fold,'epochs':epoch,'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1'],'seconds':time.time()-start}
            np.savez_compressed(dest,indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=pn)
            write(f"{conf['name']}_fold{fold}.json",rec);results.append(rec);write('development_results.json',results)
            print('OUTER_RESULT',json.dumps(rec),flush=True)
            if not isinstance(model,tuple):model.save(SCRATCH/f"{conf['name']}_fold{fold}.keras")
            del model;gc.collect()
    ranking=[]
    for c in configs:
        rr=[r for r in results if r['candidate']==c['name']]
        ranking.append({'candidate':c,'mean_robust_score':float(np.mean([r['robust_score'] for r in rr])),'mean_clean_f1':float(np.mean([r['clean']['macro_f1'] for r in rr])),'mean_noise_f1':float(np.mean([r['noise15db']['macro_f1'] for r in rr])),'std_robust_score':float(np.std([r['robust_score'] for r in rr])),'refit_epochs':int(np.median([r['epochs'] for r in rr]))})
    ranking.sort(key=lambda r:-r['mean_robust_score']);write('development_ranking.json',ranking)
    print('DEVELOPMENT_DONE',json.dumps(ranking),flush=True)
if __name__=='__main__':main()

```

## scripts/prepare_frame_study.py

```python
"""Fixed overlapping100ms/25ms-hop highband-selected frame sensitivity study."""
from pathlib import Path
import json,sys
import numpy as np,pandas as pd,soundfile as sf
from scipy.signal import resample_poly,butter,sosfilt
from coco.config import PipelineConfig
from coco.datasets import discover_dataset,group_stratified_split
from prepare_robust_audio import CACHE,REP,NATIVE,feature,norm,noise_bank,mix_noise
split=sys.argv[1] if len(sys.argv)>1 else 'development';prefix='paper_'+split
cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml');tr,va,te=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
frame=pd.concat([tr,va],ignore_index=True) if split=='development' else te
rng=np.random.default_rng(20261212);noises=noise_bank('stress_only',48000);ww={16000:[],32000:[],48000:[]};yy=[];ff=[];rr=[];manifest=[]
for r in frame.itertuples():
    source=NATIVE/'raw'/r.coconut_id/Path(r.filepath).name;a,sr=sf.read(source,dtype='float32');assert sr==44100
    starts=np.arange(0,len(a)-4410+1,1102);chunks=np.stack([a[t:t+4410] for t in starts])
    spec=np.abs(np.fft.rfft(chunks*np.hanning(4410),axis=1))**2;freq=np.fft.rfftfreq(4410,1/44100);energy=spec[:,(freq>=5000)&(freq<=15000)].sum(1)
    keep=np.flatnonzero(energy>np.quantile(energy,.9))
    if not len(keep):keep=np.array([int(energy.argmax())])
    for k in keep:
        at=int(starts[k]);z=a[at:at+4410]
        for rate in ww:
            w=resample_poly(z,rate,44100).astype(np.float32)
            if rate!=48000:w=sosfilt(butter(4,80,fs=rate,btype='highpass',output='sos').astype(np.float32),w).astype(np.float32)
            ww[rate].append(norm(w))
        yy.append(int(r.label));ff.append(r.coconut_id);rr.append(Path(r.filepath).name)
        manifest.append({'fruit':r.coconut_id,'label':int(r.label),'ridge':Path(r.filepath).name,'start_44100':at,'source':str(source),'frame_samples':4410,'overlapping_not_independent_taps':True})
w={s:np.array(v) for s,v in ww.items()};noise48=[]
for x in w[48000]:noise48.append(mix_noise(x,noises[int(rng.integers(len(noises)))],15,rng))
noise48=np.array(noise48)
for key,arr,sr in [('mel16',w[16000],16000),('mel32',w[32000],32000),('noise16',np.array([resample_poly(x,1,3).astype(np.float32) for x in noise48]),16000),('noise32',np.array([resample_poly(x,2,3).astype(np.float32) for x in noise48]),32000)]:
    x=np.stack([feature(v,sr) for v in arr])[...,None];np.save(CACHE/f'{prefix}_{key}.npy',x);print('FRAME_FEATURES',key,x.shape,flush=True)
np.savez_compressed(CACHE/f'{prefix}_events.npz',waves16=w[16000],waves32=w[32000],waves48=w[48000],noisy48=noise48,labels=np.array(yy),fruits=np.array(ff),ridges=np.array(rr))
(REP/f'{prefix}_events.json').write_text(json.dumps(manifest,indent=2)+'\n');print('FRAMES_DONE',prefix,len(yy),len(set(ff)),flush=True)

```

## scripts/run_frame_study.py

```python
"""Finite highband100ms study, same inner/outer fruit folds; no test access."""
import gc,json,time
import numpy as np
import tensorflow as tf
from research_robust_models import read_data,splits,fit,predict,metric,write,REP,SCRATCH
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
data=read_data('paper_development');folds=splits(data)
configs=[{'name':'paper_clap_linear','repr':'clap','model':'linear','C':1.0},
 {'name':'paper_clap_focal','repr':'clap','model':'mlp','hidden':[256,128,64],'focal':True,'batchnorm':True,'dropouts':[.4,.3,.2]},
 {'name':'paper_cnn32_robust','repr':'mel32','model':'cnn','robust':True,'channels':[16,24,32]}]
write('frame_candidate_grid.json',configs);results=[]
for conf in configs:
    for fold,ti,vi,oi,ov in folds:
        dest=REP/f"{conf['name']}_fold{fold}.npz"
        if dest.exists():results.append(json.loads(dest.with_suffix('.json').read_text()));continue
        start=time.time();print('FRAME_INNER',conf['name'],fold,len(ti),len(vi),flush=True)
        model,epoch,hist=fit(data,ti,vi,conf,42);write(f"{conf['name']}_fold{fold}_inner_history.json",hist)
        del model;gc.collect();print('FRAME_REFIT',conf['name'],fold,epoch,flush=True)
        model,_,_=fit(data,oi,None,conf,42,epochs=epoch)
        p=predict(model,data[conf['repr']][ov]);pn=predict(model,data[conf['repr']+'_noise'][ov])
        clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],pn)
        rec={'candidate':conf['name'],'fold':fold,'epochs':epoch,'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1'],'seconds':time.time()-start}
        np.savez_compressed(dest,indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=pn)
        write(f"{conf['name']}_fold{fold}.json",rec);results.append(rec);write('frame_results.json',results)
        if not isinstance(model,tuple):model.save(SCRATCH/f"{conf['name']}_fold{fold}.keras")
        del model;gc.collect();print('FRAME_RESULT',json.dumps(rec),flush=True)
print('FRAME_STUDY_DONE',flush=True)

```

## scripts/research_resonance.py

```python
"""High-resolution resonance-spectrum classifiers; all fits are train-fold only."""
from pathlib import Path
import json,os
import numpy as np
from scipy.signal import resample_poly
from scipy.special import softmax
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.cluster import KMeans
from research_robust_models import read_data,splits,weights,metric,write,REP,CACHE
from prepare_robust_audio import noise_bank,mix_noise,norm
FREQ=np.r_[np.linspace(80,2000,192,endpoint=False),np.geomspace(2000,7900,64)].astype(np.float32)

def resonance(w):
    z=np.asarray(w,np.float32)[160:];win=np.hanning(len(z)).astype(np.float32)
    f=np.fft.rfft(z*win,n=4096);power=(f.real*f.real+f.imag*f.imag)/np.sum(win*win)
    v=np.log(np.interp(FREQ,np.fft.rfftfreq(4096,1/16000),power)+1e-10).astype(np.float32);v-=v.mean()
    chunks=np.array_split(w,4);en=np.array([np.mean(c*c)+1e-10 for c in chunks]);en=np.log(en/en.sum()).astype(np.float32)
    crest=np.array([np.log(np.max(np.abs(w))/(np.sqrt(np.mean(w*w))+1e-8)+1e-8)],np.float32)
    return np.r_[v,en,crest].astype(np.float32)

def train_model(x,y,f,proto):
    sw=weights(y,f);sc=StandardScaler().fit(x);z=sc.transform(x).astype(np.float32);gamma=1/z.shape[1]
    centers=None
    if proto:
        centers=np.concatenate([KMeans(n_clusters=min(16,int((y==c).sum())),n_init=10,random_state=42).fit(z[y==c],sample_weight=sw[y==c]).cluster_centers_ for c in range(3)])
        z=np.exp(-gamma*np.maximum(((z[:,None,:]-centers[None,:,:])**2).sum(2),0)).astype(np.float32)
    model=LogisticRegression(C=1.,max_iter=1500).fit(z,y,sample_weight=sw)
    return sc,centers,gamma,model

def run_predict(model,x):
    sc,c,g,m=model;z=sc.transform(x).astype(np.float32)
    if c is not None:z=np.exp(-g*np.maximum(((z[:,None,:]-c[None,:,:])**2).sum(2),0)).astype(np.float32)
    return m.predict_proba(z).astype(np.float32)

def save_model(model,path):
    sc,c,g,m=model
    np.savez_compressed(path,mean=sc.mean_.astype(np.float32),scale=sc.scale_.astype(np.float32),centers=np.empty((0,len(sc.mean_)),np.float32) if c is None else c.astype(np.float32),gamma=np.float32(g),coef=m.coef_.astype(np.float32),intercept=m.intercept_.astype(np.float32))

def make_training(data,ix,robust,seed):
    w=data['waves16'][ix];y=data['labels'][ix];f=data['fruits'][ix];x=[np.stack([resonance(a) for a in w])]
    if robust:
        ns=noise_bank('training_noise',16000);rng=np.random.default_rng(seed)
        for _ in range(2):
            out=[]
            for a in w:
                z=mix_noise(a,ns[int(rng.integers(len(ns)))],float(rng.uniform(15,35)),rng)
                hz=np.fft.rfft(z);db=np.interp(np.linspace(0,1,len(hz)),np.linspace(0,1,8),rng.uniform(-4,4,8));z=norm(np.fft.irfft(hz*10**(db/20),n=len(z)))
                out.append(resonance(z))
            x.append(np.stack(out))
    return np.concatenate(x),np.tile(y,len(x)),np.tile(f,len(x))

def main():
    data=read_data();a=np.load(CACHE/'development_events.npz');wave_noise=np.array([resample_poly(x,1,3).astype(np.float32) for x in a['noisy48']]);clean=np.stack([resonance(x) for x in data['waves16']]);noise=np.stack([resonance(x) for x in wave_noise])
    np.save(CACHE/'development_resonance.npy',clean);np.save(CACHE/'development_resonance_noise.npy',noise)
    configs=[{'name':'resonance_linear','proto':False,'robust':False},{'name':'resonance_rbf_centers','proto':True,'robust':False},{'name':'resonance_robust_rbf_centers','proto':True,'robust':True}]
    write('resonance_candidate_grid.json',configs);results=[]
    for conf in configs:
        for fold,ti,vi,oi,ov in splits(data):
            print('RESONANCE_TRAIN',conf['name'],fold,flush=True)
            x,y,f=make_training(data,oi,conf['robust'],42+fold);model=train_model(x,y,f,conf['proto'])
            p=run_predict(model,clean[ov]);n=run_predict(model,noise[ov]);cm=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);nm=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],n)
            rec={'candidate':conf['name'],'fold':fold,'epochs':1,'clean':cm,'noise15db':nm,'robust_score':.7*cm['macro_f1']+.3*nm['macro_f1']}
            save_model(model,CACHE/'models'/f"{conf['name']}_fold{fold}_weights.npz")
            np.savez_compressed(REP/f"{conf['name']}_fold{fold}.npz",indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=n)
            write(f"{conf['name']}_fold{fold}.json",rec);results.append(rec);write('resonance_results.json',results);print('RESONANCE_RESULT',json.dumps(rec),flush=True)
    print('RESONANCE_STUDY_DONE',flush=True)
if __name__=='__main__':main()

```

## scripts/ensemble_robust_oof.py

```python
"""Prespecified three-seed OOF sensitivity for the top two phase1 students."""
import gc,json,time,sys
import numpy as np
import tensorflow as tf
from research_robust_models import read_data,splits,fit,predict,metric,write,REP,SCRATCH,CONFIGS
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
result=json.loads((REP/'ensemble_results.json').read_text()) if (REP/'ensemble_results.json').exists() else []
for name in (sys.argv[1:] or ['cnn16_robust','cnn32_robust']):
    data=read_data('paper_development' if name.startswith('paper_') else 'development');folds=splits(data)
    configs=CONFIGS+json.loads((REP/'frame_candidate_grid.json').read_text())
    conf=next(c for c in configs if c['name']==name)
    for fold,ti,vi,oi,ov in folds:
        base=np.load(REP/f'{name}_fold{fold}.npz');epoch=json.loads((REP/f'{name}_fold{fold}.json').read_text())['epochs'];pp=[base['probabilities']];nn=[base['noisy_probabilities']]
        for seed in [17,73]:
            dest=REP/f'{name}_seed{seed}_fold{fold}.npz'
            if dest.exists():
                z=np.load(dest);pp.append(z['probabilities']);nn.append(z['noisy_probabilities']);continue
            print('ENSEMBLE_REFIT',name,fold,seed,epoch,flush=True)
            model,_,_=fit(data,oi,None,conf,seed,epochs=epoch)
            p=predict(model,data[conf['repr']][ov]);n=predict(model,data[conf['repr']+'_noise'][ov]);pp.append(p);nn.append(n)
            np.savez_compressed(dest,probabilities=p,noisy_probabilities=n)
            model.save(SCRATCH/f'{name}_seed{seed}_fold{fold}.keras');del model;gc.collect()
        p=np.mean(pp,0);n=np.mean(nn,0);clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],n)
        rec={'candidate':name+'_ensemble','fold':fold,'epochs':epoch,'seeds':[42,17,73],'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1']}
        np.savez_compressed(REP/f'{name}_ensemble_fold{fold}.npz',indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=n)
        write(f'{name}_ensemble_fold{fold}.json',rec);result=[r for r in result if not (r['candidate']==rec['candidate'] and r['fold']==fold)];result.append(rec);write('ensemble_results.json',result);print('ENSEMBLE_RESULT',json.dumps(rec),flush=True)
print('ENSEMBLE_STUDY_DONE',flush=True)

```

## scripts/select_robust_candidate.py

```python
"""Select using development OOF only; lock before any historical test call."""
from pathlib import Path
import json,re,hashlib,sys
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.metrics import f1_score,balanced_accuracy_score,confusion_matrix
from research_robust_models import REP,CONFIGS,fruit_probs

def aggregate(f,r,p,rule):
    ids,mean=fruit_probs(f,r,p)
    if rule=='ridge_mean':return ids,mean
    out=[]
    for key,mp in zip(ids,mean):
        v=np.eye(3,dtype=np.float32)[p[f==key].argmax(1)].mean(0)
        v=v+np.float32(1e-6)*mp;out.append(v/v.sum())
    return ids,np.array(out)

def scores(y,p):
    pred=p.argmax(1)
    return {'accuracy':float(np.mean(y==pred)),'macro_f1':float(f1_score(y,pred,labels=[0,1,2],average='macro',zero_division=0)),'balanced_accuracy':float(balanced_accuracy_score(y,pred)),'confusion_matrix':confusion_matrix(y,pred,labels=[0,1,2]).tolist()}

def main():
    if (REP/'historical_test_evaluation.json').exists():
        raise RuntimeError('Historical test already evaluated; selection is frozen. Use a separate experiment with a fresh confirmation protocol.')
    names=sorted({p.stem.rsplit('_fold',1)[0] for p in REP.glob('*_fold?.npz') if '_seed' not in p.name})
    ranking=[];caches={}
    for name in names:
        rows=[];full=[]
        for k in range(3):
            path=REP/f'{name}_fold{k}.npz'
            if not path.exists():break
            a=np.load(path);rows.append(a)
        if len(rows)!=3:continue
        for rule in ['ridge_mean','vote']:
            foldrows=[];ff=[];yy=[];pp=[];nn=[]
            for a in rows:
                ids,p=aggregate(a['fruits'],a['ridges'],a['probabilities'],rule);_,n=aggregate(a['fruits'],a['ridges'],a['noisy_probabilities'],rule)
                y=np.array([a['labels'][np.flatnonzero(a['fruits']==f)[0]] for f in ids]);clean=scores(y,p);noise=scores(y,n)
                foldrows.append({'clean':clean,'noise15db':noise,'score':.7*clean['macro_f1']+.3*noise['macro_f1']})
                ff.extend(ids);yy.extend(y);pp.extend(p);nn.extend(n)
            y=np.array(yy);p=np.array(pp);n=np.array(nn);fs=np.array(ff)
            assert len(set(fs))==109 and len(fs)==109
            rec={'name':name,'aggregation':rule,'mean_robust_score':float(np.mean([r['score'] for r in foldrows])),'std_robust_score':float(np.std([r['score'] for r in foldrows])),'mean_clean_f1':float(np.mean([r['clean']['macro_f1'] for r in foldrows])),'mean_noise_f1':float(np.mean([r['noise15db']['macro_f1'] for r in foldrows])),'pooled_clean':scores(y,p),'pooled_noise':scores(y,n),'folds':foldrows}
            ranking.append(rec);caches[(name,rule)]=(fs,y,p,n)
    ranking.sort(key=lambda r:-r['mean_robust_score'])
    (REP/'all_development_ranking.json').write_text(json.dumps(ranking,indent=2)+'\n')
    # Head-only CLAP requires a Windows encoder; select a separate deployable model.
    deploy=[r for r in ranking if not r['name'].startswith('clap') and 'clap' not in r['name'] and not r['name'].endswith('_rbf')]
    selected=deploy[0];teacher=next((r for r in ranking if 'clap' in r['name']),None)
    fs,y,p,n=caches[(selected['name'],selected['aggregation'])]
    # Temperature calibrated on selected OOF fruit probabilities. Selection bias remains.
    def nll(logt):
        q=softmax(np.log(np.clip(p,1e-7,1))/np.exp(logt),axis=1)
        return -np.log(np.clip(q[np.arange(len(y)),y],1e-7,1)).mean()
    opt=minimize_scalar(nll,bounds=(np.log(.3),np.log(5)),method='bounded');temp=float(np.exp(opt.x));cp=softmax(np.log(np.clip(p,1e-7,1))/temp,axis=1)
    policies=[]
    for threshold in [.5,.6,.7,.8,.9]:
        accepted=cp.max(1)>=threshold;count=int(accepted.sum());wrong=int((cp.argmax(1)[accepted]!=y[accepted]).sum())
        policies.append({'threshold':threshold,'accepted':count,'total':len(y),'coverage':count/len(y),'errors':wrong,'error_rate':wrong/count if count else None,'accepted_true_class_counts':np.bincount(y[accepted],minlength=3).tolist()})
    # This is an empirical OOF policy, never a guaranteed confidence/accuracy claim.
    eligible=[r for r in policies if r['accepted']>=30 and r['error_rate']<=.1 and min(r['accepted_true_class_counts'])>=1]
    policy=max(eligible,key=lambda r:r['accepted']) if eligible else None
    epochs=[json.loads((REP/f"{selected['name']}_fold{k}.json").read_text())['epochs'] for k in range(3)]
    lock={'selected_deployable':selected,'best_windows_teacher':teacher,'ranking_file':'all_development_ranking.json','refit_epochs':int(np.median(epochs)),'epochs_by_fold':epochs,'ensemble_seeds':[42,17,73] if selected['name'].endswith('_ensemble') else [42],'temperature':temp,'empirical_oof_rejection_policy':policy,'policy_grid':policies,'calibration_warning':'OOF used for architecture/aggregation selection and calibration; not independent confirmation. Acceptance is not a guarantee.','historical_test_opened_this_round':False,'distillation_gate':bool(teacher and teacher['mean_robust_score']>selected['mean_robust_score'])}
    np.savez_compressed(REP/'selected_oof_fruit.npz',fruits=fs,labels=y,probabilities=p,noisy_probabilities=n,calibrated_probabilities=cp)
    (REP/('preliminary_selection.json' if '--preliminary' in sys.argv else 'selection_locked.json')).write_text(json.dumps(lock,indent=2)+'\n')
    print('SELECTED',json.dumps(lock),flush=True)
if __name__=='__main__':main()

```

## scripts/distill_robust_candidate.py

```python
"""Gate distillation on development evidence; train teacher only inside each split."""
import gc,json
import numpy as np
import tensorflow as tf
from scipy.special import softmax
from research_robust_models import REP,SCRATCH,CONFIGS,read_data,splits,fit,predict,metric,write
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
lock=json.loads((REP/'preliminary_selection.json').read_text())
if not lock['distillation_gate']:
    write('distillation_status.json',{'performed':False,'reason':'No teacher robustness score above selected deployable student on development'});print('DISTILL_SKIPPED',flush=True);raise SystemExit(0)
name=lock['best_windows_teacher']['name'];paper=name.startswith('paper_');prefix='paper_development' if paper else 'development'
configs=CONFIGS+json.loads((REP/'frame_candidate_grid.json').read_text());teacher=next(c for c in configs if c['name']==name)
conf={'name':('paper_' if paper else '')+'cnn32_distilled','repr':'mel32','model':'cnn','robust':True,'channels':[16,24,32],'teacher_name':name,'teacher_temperature':2.0,'supervised_fraction':.5}
write('distillation_candidate_grid.json',[conf]);data=read_data(prefix);folds=splits(data);records=[]
for fold,ti,vi,oi,ov in folds:
    dest=REP/f"{conf['name']}_fold{fold}.npz"
    if dest.exists():records.append(json.loads(dest.with_suffix('.json').read_text()));continue
    tepoch=json.loads((REP/f'{name}_fold{fold}.json').read_text())['epochs']
    # Inner student's teacher must not see inner validation labels in training.
    print('DISTILL_INNER_TEACHER',fold,name,tepoch,flush=True)
    m,_,_=fit(data,ti,None,teacher,42,epochs=tepoch);soft=np.zeros((len(data['labels']),3),np.float32)
    soft[ti]=softmax(np.log(np.clip(predict(m,data[teacher['repr']][ti]),1e-7,1))/2,axis=1)
    del m;gc.collect();student,epoch,hist=fit(data,ti,vi,conf,42,soft_targets=soft)
    write(f"{conf['name']}_fold{fold}_inner_history.json",hist);del student;gc.collect()
    print('DISTILL_OUTER_TEACHER',fold,tepoch,'student_epoch',epoch,flush=True)
    m,_,_=fit(data,oi,None,teacher,42,epochs=tepoch)
    soft=np.zeros((len(data['labels']),3),np.float32);soft[oi]=softmax(np.log(np.clip(predict(m,data[teacher['repr']][oi]),1e-7,1))/2,axis=1)
    del m;gc.collect();student,_,_=fit(data,oi,None,conf,42,epochs=epoch,soft_targets=soft)
    p=predict(student,data['mel32'][ov]);n=predict(student,data['mel32_noise'][ov]);clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],n)
    rec={'candidate':conf['name'],'fold':fold,'epochs':epoch,'teacher_epochs':tepoch,'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1']}
    np.savez_compressed(dest,indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=n)
    write(f"{conf['name']}_fold{fold}.json",rec);student.save(SCRATCH/f"{conf['name']}_fold{fold}.keras");records.append(rec);write('distillation_results.json',records);print('DISTILL_RESULT',json.dumps(rec),flush=True)
write('distillation_status.json',{'performed':True,'teacher':name,'student':conf,'historical_test_used':False})
print('DISTILL_COMPLETED',flush=True)

```

## scripts/export_robust_candidate.py

```python
"""Refit the locked CNN on development and export float32, without opening test."""
from pathlib import Path
import json,hashlib,zlib
import numpy as np
import tensorflow as tf
from research_robust_models import REP,read_data,fit,CONFIGS
from coco.export_tflite import export_tflite_float32,export_c_array
OUT=Path('artifacts/robust_research/selected');OUT.mkdir(parents=True,exist_ok=True)
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
lock=json.loads((REP/'selection_locked.json').read_text());name=lock['selected_deployable']['name'];base=name.removesuffix('_ensemble')
configs=CONFIGS+json.loads((REP/'frame_candidate_grid.json').read_text());conf=next(c for c in configs if c['name']==base)
assert conf['model']=='cnn','Exporter handles selected CNN only; do not silently substitute another winner'
prefix='paper_development' if base.startswith('paper_') else 'development';data=read_data(prefix);ix=np.arange(len(data['labels']));members=[]
for seed in lock['ensemble_seeds']:
    model,_,_=fit(data,ix,None,conf,seed,epochs=lock['refit_epochs']);model.name=f'robust_member_{seed}';model.save(OUT/f'member_{seed}.keras');members.append(model);print('FINAL_REFIT',seed,lock['refit_epochs'],flush=True)
if len(members)==1:model=members[0]
else:
    inp=tf.keras.Input(shape=data[conf['repr']].shape[1:],name='robust_log_mel')
    model=tf.keras.Model(inp,tf.keras.layers.Average()([m(inp,training=False) for m in members]),name='robust_float32_ensemble')
model.save(OUT/'cnn_model.keras');path=export_tflite_float32(model,OUT/'model_float32.tflite');b=path.read_bytes();packed=zlib.compress(b,9);(OUT/'model_float32.tflite.zlib').write_bytes(packed)
assert zlib.decompress(packed)==b
export_c_array(path,OUT/'esp32/model_data.h',OUT/'esp32/model_data.cc')
it=tf.lite.Interpreter(model_path=str(path),experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors();assert not any(t['dtype'] in (np.int8,np.uint8,np.int16) for t in it.get_tensor_details())
ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index'];indices=np.linspace(0,len(ix)-1,54,dtype=int);x=data[conf['repr']][indices];kp=model.predict(x,verbose=0);p=[]
for a in x:it.set_tensor(ii,a[None]);it.invoke();p.append(it.get_tensor(oi)[0].copy())
p=np.array(p);err=float(abs(kp-p).max());assert err<1e-4 and np.array_equal(kp.argmax(1),p.argmax(1))
np.savez_compressed(OUT/'development_verification.npz',inputs=x,probabilities=p,fruits=data['fruits'][indices],labels=data['labels'][indices])
sr=16000 if conf['repr']=='mel16' else 32000;frames=x.shape[2]
manifest={'frontend_id':'robust-highband-frame-v2' if base.startswith('paper_') else 'robust-event-v2','candidate':name,'class_names':['premature','mature','overmature'],'sample_rate':sr,'window_samples':int(sr*frames/100),'feature_shape':list(x.shape[1:]),'n_mels':x.shape[1],'n_fft':512 if sr==16000 else 1024,'win_length':sr//40,'hop_length':sr//100,'fmin':80,'fmax':8000 if sr==16000 else 15000,'log_eps':1e-6,'precision':'float32','models':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [path,OUT/'cnn_model.keras']},'model_bytes':len(b),'lossless_bytes':len(packed),'parameters':model.count_params(),'seeds':lock['ensemble_seeds'],'epochs':lock['refit_epochs'],'aggregation':lock['selected_deployable']['aggregation'],'temperature':lock['temperature'],'empirical_oof_rejection_policy':lock['empirical_oof_rejection_policy'],'calibration_scope':'selected development OOF only, not target-microphone calibrated','keras_vs_tflite_max_error':err,'operators':[o['op_name'] for o in it._get_ops_details()],'deployment_status':'research_candidate_not_field_validated','historical_test_not_opened_at_export':True}
(OUT/'model_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');(REP/'export_summary.json').write_text(json.dumps(manifest,indent=2)+'\n');print('EXPORT_DONE',json.dumps(manifest),flush=True)

```

## scripts/evaluate_robust_holdout.py

```python
"""One historical test evaluation after final selection/export; never searches models."""
from pathlib import Path
import json,hashlib
import numpy as np
import tensorflow as tf
from scipy.special import softmax
from research_robust_models import REP,CACHE,read_data
from select_robust_candidate import aggregate,scores
OUT=Path('artifacts/robust_research/selected');LOCK=REP/'selection_locked.json'
assert not (REP/'historical_test_evaluation.json').exists(),'Historical evaluation already exists; no repeated tuning'
lock=json.loads(LOCK.read_text());manifest=json.loads((OUT/'model_manifest.json').read_text());paper=manifest['frontend_id']=='robust-highband-frame-v2';prefix='paper_test' if paper else 'test'
data=read_data(prefix);x=data['mel32' if manifest['sample_rate']==32000 else 'mel16'];xn=data['mel32_noise' if manifest['sample_rate']==32000 else 'mel16_noise']
it=tf.lite.Interpreter(model_path=str(OUT/'model_float32.tflite'),experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors();ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index']
def run(x):
    pp=[]
    for a in x:it.set_tensor(ii,a[None]);it.invoke();pp.append(it.get_tensor(oi)[0].copy())
    return np.array(pp)
p=run(x);n=run(xn);rule=manifest['aggregation'];ids,fp=aggregate(data['fruits'],data['ridges'],p,rule);_,fn=aggregate(data['fruits'],data['ridges'],n,rule);y=np.array([data['labels'][np.flatnonzero(data['fruits']==f)[0]] for f in ids]);cal=softmax(np.log(np.clip(fp,1e-7,1))/manifest['temperature'],axis=1)
policy=manifest['empirical_oof_rejection_policy'];accepted=np.zeros(len(ids),bool) if policy is None else cal.max(1)>=policy['threshold']
rows=[{'fruit':str(f),'true_label':int(t),'prediction':int(z.argmax()),'probabilities':z.tolist(),'calibrated_probabilities':c.tolist(),'accepted_under_empirical_policy':bool(a)} for f,t,z,c,a in zip(ids,y,fp,cal,accepted)]
report={'selection_sha256':hashlib.sha256(LOCK.read_bytes()).hexdigest(),'model_sha256':manifest['models']['model_float32.tflite'],'candidate':manifest['candidate'],'event_windows':len(x),'source_recordings':len(set(zip(data['fruits'],data['ridges']))),'fruit_count':len(ids),'clean':scores(y,fp),'noise15db_synthetic':scores(y,fn),'calibration_policy':policy,'accepted':int(accepted.sum()),'coverage':float(accepted.mean()),'accepted_errors':int((fp.argmax(1)[accepted]!=y[accepted]).sum()),'fruit_predictions':rows,'limitations':['Historically reused18-fruit test, not new confirmation.','Only1 premature fruit.','Overlapping frame candidates are not independent physical taps.','Synthetic stress is post-segmentation corruption, not target microphone QA.','Policy calibrated after model selection on development OOF, not independent.','Gõ bằng tay target domain not yet recorded.']}
(REP/'historical_test_evaluation.json').write_text(json.dumps(report,indent=2)+'\n')
# One distinct first selected frame for each of54 real source recordings, not duplicated taps.
first=[];seen=set()
for j,(f,r) in enumerate(zip(data['fruits'],data['ridges'])):
    if (f,r) not in seen:first.append(j);seen.add((f,r))
assert len(first)==54
v=np.array(first);waves=data['waves32' if manifest['sample_rate']==32000 else 'waves16'][v]
np.savez_compressed(CACHE/'hardware_verification.npz',inputs=x[v],probabilities=p[v],pcm_windows=waves,fruits=data['fruits'][v],labels=data['labels'][v],ridges=data['ridges'][v])
np.savez_compressed(REP/'historical_event_predictions.npz',fruits=data['fruits'],ridges=data['ridges'],labels=data['labels'],probabilities=p,noisy_probabilities=n)
print('HISTORICAL_TEST_DONE',json.dumps(report),flush=True)

```

## scripts/predict_robust.py

```python
"""Run the locked highband research model on one or more recordings of ONE fruit."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np,soundfile as sf
from scipy.special import softmax
from coco.robust_frontend import highband_frames,logmel_window
from coco.export_tflite import run_tflite_inference

def main():
    p=argparse.ArgumentParser();p.add_argument('wavs',nargs='+',help='Recordings of one fruit; never mix fruit IDs');p.add_argument('--model-dir',default='artifacts/robust_research/selected');a=p.parse_args()
    root=Path(a.model_dir);m=json.loads((root/'model_manifest.json').read_text());model=root/'model_float32.tflite'
    assert hashlib.sha256(model.read_bytes()).hexdigest()==m['models'][model.name],'Model hash differs'
    if m['frontend_id']!='robust-highband-frame-v2':raise ValueError('This CLI supports highband-frame v2 only')
    results=[];flags=[]
    for path in a.wavs:
        x,sr=sf.read(path,dtype='float32');waves,offsets=highband_frames(x,sr,m['sample_rate']);features=np.stack([logmel_window(w,m['sample_rate']) for w in waves])[...,None]
        assert list(features.shape[1:])==m['feature_shape']
        pred,_=run_tflite_inference(model,features)
        if not np.isfinite(pred).all():raise ValueError('Nonfinite output; no label returned')
        results.append(pred)
        if np.mean(np.abs(x)>=.999)>.05:flags.append('possible_clipping')
    mean=np.mean([r.mean(0) for r in results],0)
    if m['aggregation']=='vote':
        prob=np.eye(3)[np.concatenate(results).argmax(1)].mean(0)+1e-6*mean;prob/=prob.sum()
    else:prob=mean
    calibrated=softmax(np.log(np.clip(prob,1e-7,1))/m['temperature']);policy=m['empirical_oof_rejection_policy'];accepted=bool(policy and calibrated.max()>=policy['threshold'] and not flags)
    out={'predicted_label':m['class_names'][int(prob.argmax())],'probabilities':prob.tolist(),'oof_calibrated_probabilities':calibrated.tolist(),'empirical_oof_policy':'accepted_experimental' if accepted else 'uncertain','recordings':len(results),'candidate_frames':sum(map(len,results)),'confirmed_physical_taps':None,'quality_flags':flags,'target_microphone_calibrated':False,'model_sha256':m['models'][model.name]}
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()

```

## scripts/export_robust_firmware.py

```python
"""Generate lossless weights/DSP tables; raw PCM fixtures stay outside Git."""
from pathlib import Path
import json,hashlib,shutil
import numpy as np,librosa
from scipy.signal import get_window
CACHE=Path('/home/billy/CoCo-training-cache/robust-20261212');OUT=Path('artifacts/robust_research/selected');F=Path('firmware/esp32s3_robust');WIN=Path('/mnt/c/Users/Billy/CoCo-robust/esp32s3_robust')
WIN.mkdir(parents=True,exist_ok=True);m=json.loads((OUT/'model_manifest.json').read_text());
if not (CACHE/'hardware_verification.npz').exists():
    import soundfile as sf
    from coco.robust_frontend import highband_frames,logmel_window
    v=np.load(OUT/'hardware_features.npz');sources=json.loads((OUT/'hardware_source_manifest.json').read_text());pcm=[]
    for i,row in enumerate(sources):
        x,sr=sf.read(row['source'],dtype='float32');waves,off=highband_frames(x,sr);w=waves[0];np.testing.assert_array_equal(logmel_window(w),v['inputs'][i,...,0]);pcm.append(w)
    np.savez_compressed(CACHE/'hardware_verification.npz',pcm_windows=np.array(pcm),**{k:v[k] for k in v.files})
a=np.load(CACHE/'hardware_verification.npz');assert a['inputs'].shape==(54,64,10,1)
b=(OUT/'model_float32.tflite.zlib').read_bytes();raw=(OUT/'model_float32.tflite').read_bytes();assert hashlib.sha256(raw).hexdigest()==m['models']['model_float32.tflite']
window=np.pad(get_window('hann',800,fftbins=True).astype(np.float32),(112,112));mel=librosa.filters.mel(sr=32000,n_fft=1024,n_mels=64,fmin=80,fmax=15000).astype(np.float32).ravel();angles=-2*np.pi*np.arange(512)/1024;twiddle=np.stack([np.cos(angles),np.sin(angles)],1).astype(np.float32).ravel()
header='#pragma once\n#include <cstdint>\nnamespace coco_robust {\n'+f'constexpr unsigned kRawModelSize={len(raw)},kModelBlobSize={len(b)};\n'+'extern const uint8_t kModelBlob[kModelBlobSize],kModelSha[32];\nextern const float kWindow[1024],kMel[32832],kTwiddle[1024];\n}\n'
(F/'assets.h').write_text(header)
def floats(name,x):
    v=np.asarray(x,np.float32);flat=v.ravel();body=',\n'.join(','.join(f'{z:.9e}f' for z in flat[i:i+8]) for i in range(0,len(flat),8));dims=''.join(f'[{n}]' for n in v.shape)
    return f'const float {name}{dims}={{\n{body}\n}};\n'
body='#include "assets.h"\nnamespace coco_robust {\n'
body+='alignas(16) const uint8_t kModelBlob[kModelBlobSize]={'+','.join(f'0x{x:02x}' for x in b)+'};\n'
body+='const uint8_t kModelSha[32]={'+','.join(f'0x{x:02x}' for x in hashlib.sha256(raw).digest())+'};\n'
for name,x in [('kWindow',window),('kMel',mel),('kTwiddle',twiddle)]:body+=floats(name,x)
(F/'assets.cpp').write_text(body+'}\n')
for p in F.iterdir():
    if p.is_file():shutil.copy2(p,WIN/p.name)
fixture='#pragma once\nnamespace coco_robust {\nconstexpr unsigned kCount=54;\n'
for name,key in [('kPcm','pcm_windows'),('kFeatures','inputs'),('kScores','probabilities')]:
    x=a[key];x=x.reshape((54,-1));fixture+=floats(name,x)
(WIN/'verification_fixture.h').write_text(fixture+'}\n')
with open(CACHE/'native_dsp_vectors.bin','wb') as f:
    f.write(np.uint32(54).tobytes())
    for pcm,feat in zip(a['pcm_windows'],a['inputs']):f.write(pcm.astype('<f4').tobytes());f.write(feat.astype('<f4').tobytes())
print('GENERATED',len(raw),len(b),'fixture_cpp_bytes',len(fixture.encode()),'scratch',WIN,flush=True)

```

## scripts/capture_robust_serial.py

```python
"""USB-host serial measurement only; code/build/evaluation remain Windows/WSL."""
import argparse,time,serial
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--port',default='/dev/cu.usbmodem101');p.add_argument('--output',type=Path,required=True);p.add_argument('--resets',type=int,default=3);p.add_argument('--marker',default='ROBUST_READY');a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
with serial.Serial(a.port,115200,timeout=.5) as s:
    for boot in range(1,a.resets+1):
        s.reset_input_buffer();s.dtr=False;s.rts=True;time.sleep(.1);s.rts=False;deadline=time.monotonic()+60
        with (a.output/f'boot{boot}.txt').open('w') as log:
            while time.monotonic()<deadline:
                data=s.readline()
                if not data:continue
                line=data.decode('utf-8','replace').rstrip();log.write(line+'\n');log.flush()
                if any(k in line for k in ['FAIL','Guru Meditation','Stack canary']):raise RuntimeError(line)
                if line.startswith(('ROBUST_BEGIN','MODEL_SHA256','ALLOC','ROBUST_TEST')) or a.marker in line:print('boot',boot,line,flush=True)
                if a.marker in line:break
            else:raise TimeoutError(f'Boot{boot} incomplete')
print('CAPTURE_COMPLETED',flush=True)

```

## scripts/summarize_robust_hardware.py

```python
"""Reproduce hardware summary from tracked raw final-boot logs, not synthetic timing."""
from pathlib import Path
import json,re
import numpy as np
R=Path('reports/robust_research');H=R/'hardware';rows=[];vectors=[];arenas=[]
for boot in range(1,4):
    text=(H/'device-final'/f'boot{boot}.txt').read_text()
    assert 'ROBUST_READY' in text and 'bf0aadc4efa6ff1d9eb72d292c629237e4e8ba63399bbd04fdb1f7b44194e743 match=1' in text
    assert 'FAULTS no_signal_rejected=1 nan_rejected=1 null_rejected=1' in text
    for line in text.splitlines():
        if not line.startswith(('ROBUST_TEST','ALLOC','VECTOR')):continue
        pairs=dict(re.findall(r'([A-Za-z0-9_]+)=([0-9.eE+-]+)',line));p={k:float(v) if '.' in v or 'e' in v.lower() else int(v) for k,v in pairs.items()}
        if line.startswith('ROBUST_TEST'):rows.append(p)
        elif line.startswith('ALLOC'):arenas.append(p)
        else:vectors.append({'boot':boot,**p})
assert len(vectors)==162
for x in rows:assert x['n']==54 and x['failures']==x['class_failures']==0 and x['max_score_error']<1e-4
text=(H/'restored-baseline-final'/'boot1.txt').read_text();assert '44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432' in text and 'READY commands=' in text
assert 'Hash of data verified' in (H/'restore-final.txt').read_text()
h={'boots':3,'frames_per_boot':54,'numerical_failures':0,'class_failures':0,'max_feature_error':max(x['max_feature_error'] for x in rows),'max_score_error':max(x['max_score_error'] for x in rows),'arena_used':arenas[0]['arena_used'],'arena_reserve':arenas[0]['arena_reserve'],'free_internal':min(x['free_internal'] for x in rows),'free_psram':min(x['free_psram'] for x in rows),'stack_free':min(x['stack_free'] for x in rows),'dsp_median_us':float(np.median([x['dsp_us'] for x in vectors])),'invoke_median_us':float(np.median([x['invoke_us'] for x in vectors])),'invoke_p95_us':float(np.percentile([x['invoke_us'] for x in vectors],95)),'fault_guards_on_chip_passed':['silence','NaN','null'],'current_board':'baseline_fullconfig_restored','current_model_sha256':'44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432','restore_flash_hash_verified':True,'only_cut_PCM_to_logmel_and_model_on_chip':True,'new_raw_capture_detector_highpass_not_ported':True,'per_boot':rows}
(R/'hardware_summary.json').write_text(json.dumps(h,indent=2)+'\n')
print('HARDWARE_SUMMARY_VERIFIED')

```

## src/coco/robust_frontend.py

```python
"""Declared highband-frame v2 research frontend; PCM containers are not model quantization."""
from __future__ import annotations
from math import gcd
import numpy as np
import librosa
from scipy.signal import butter,sosfilt,resample_poly
from coco.preprocessing import normalize_amplitude


def logmel_window(waveform: np.ndarray, sample_rate: int=32000) -> np.ndarray:
    w=np.asarray(waveform,dtype=np.float32)
    if sample_rate not in (16000,32000) or w.ndim!=1 or not np.isfinite(w).all():
        raise ValueError('Expected finite mono float32 waveform at16/32kHz')
    frames=round(len(w)*100/sample_rate)
    if frames not in (10,20):raise ValueError('Expected100ms or200ms window')
    m=librosa.feature.melspectrogram(y=w,sr=sample_rate,n_fft=512 if sample_rate==16000 else 1024,hop_length=sample_rate//100,win_length=sample_rate//40,n_mels=40 if sample_rate==16000 else 64,fmin=80,fmax=8000 if sample_rate==16000 else 15000,power=2.0,center=True,pad_mode='constant')
    return np.log(m+np.float32(1e-6))[:,:frames].astype(np.float32)


def highband_frames(signal: np.ndarray,sample_rate: int,target_rate: int=32000):
    """Fixed100ms frames/25ms hop, energy5..15kHz top10%; no claim of independent taps.

    Native44.1kHz reproduces the study cache. On32/48kHz captures the time/frequency
    definition is retained, but this target microphone domain is not validated.
    """
    x=np.asarray(signal,np.float32)
    if x.ndim!=1 or not np.isfinite(x).all() or not 32000<=sample_rate<=96000:
        raise ValueError('Highband model requires finite mono audio at>=32kHz; do not upsample16k data')
    size=round(sample_rate*.1);hop=int(sample_rate*.025)
    if len(x)<size or len(x)>sample_rate*30:raise ValueError('Expected0.1..30seconds of audio')
    if np.max(np.abs(x))<1e-7:raise ValueError('No signal')
    starts=np.arange(0,len(x)-size+1,hop);chunks=np.stack([x[t:t+size] for t in starts])
    spec=np.abs(np.fft.rfft(chunks*np.hanning(size),axis=1))**2;freq=np.fft.rfftfreq(size,1/sample_rate);en=spec[:,(freq>=5000)&(freq<=15000)].sum(1)
    keep=np.flatnonzero(en>np.quantile(en,.9))
    if len(keep)==0:keep=np.array([int(en.argmax())])
    waves=[];offsets=[];d=gcd(sample_rate,target_rate)
    sos=butter(4,80,fs=target_rate,btype='highpass',output='sos').astype(np.float32)
    for k in keep:
        z=resample_poly(chunks[k],target_rate//d,sample_rate//d).astype(np.float32)
        z=sosfilt(sos,z).astype(np.float32);z=normalize_amplitude(z)
        if np.any(z):waves.append(z);offsets.append(int(starts[k]))
    if not waves:raise ValueError('No usable signal after filtering')
    return np.array(waves,np.float32),np.array(offsets)

```

## src/coco/models/cnn.py

```python
"""Small 2D CNN for 40x20 log-mel spectrogram coconut maturity classification."""

from __future__ import annotations

import numpy as np
import tensorflow as tf
from sklearn.metrics import f1_score
from sklearn.utils.class_weight import compute_class_weight


def compute_balanced_class_weights(y: np.ndarray, num_classes: int) -> dict[int, float]:
    """Compute balanced class weights for cross-entropy loss."""
    classes = np.arange(num_classes)
    present = np.unique(y)
    weights = compute_class_weight(class_weight="balanced", classes=present, y=y)
    weight_map = {int(c): 1.0 for c in classes}
    for c, w in zip(present, weights):
        weight_map[int(c)] = float(w)
    return weight_map


def build_small_cnn(
    input_shape: tuple[int, int, int] = (40, 20, 1),
    num_classes: int = 3,
    channels: tuple[int, int, int] = (8, 16, 32),
    dropout_rate: float = 0.15,
    learning_rate: float = 1e-3,
    head: str = "gap",
    input_mean: float = 0.0,
    input_std: float = 1.0,
) -> tf.keras.Model:
    """Build 3-block 2D CNN (Conv3x3 + BN + ReLU + MaxPool, 8-16-32, GAP, Dense)."""
    inputs = tf.keras.Input(shape=input_shape, name="log_mel_input")
    if head not in {"gap", "spectral", "frequency"}:
        raise ValueError(f"Unsupported CNN head: {head}")
    if input_std <= 0:
        raise ValueError("input_std must be positive")
    x = tf.keras.layers.Rescaling(
        1.0 / input_std, offset=-input_mean / input_std, name="input_normalization"
    )(inputs)
    for idx, ch in enumerate(channels, start=1):
        x = tf.keras.layers.Conv2D(
            filters=ch,
            kernel_size=(3, 3),
            padding="same",
            use_bias=False,
            name=f"conv_{idx}",
        )(x)
        x = tf.keras.layers.BatchNormalization(name=f"bn_{idx}")(x)
        x = tf.keras.layers.ReLU(name=f"relu_{idx}")(x)
        x = tf.keras.layers.MaxPooling2D(pool_size=(2, 2), name=f"pool_{idx}")(x)

    if head == "frequency":
        x = tf.keras.layers.AveragePooling2D(
            pool_size=(1, int(x.shape[2])), name="time_average"
        )(x)
        x = tf.keras.layers.Flatten(name="frequency_flatten")(x)
    elif head == "spectral":
        # Preserve frequency location: resonance bands carry maturity information.
        x = tf.keras.layers.Flatten(name="spectral_flatten")(x)
        x = tf.keras.layers.Dense(24, activation="relu", name="spectral_embedding")(x)
    else:
        x = tf.keras.layers.GlobalAveragePooling2D(name="gap")(x)
    if dropout_rate > 0:
        x = tf.keras.layers.Dropout(dropout_rate, name="dropout")(x)
    outputs = tf.keras.layers.Dense(
        num_classes, activation="softmax", name="classifier"
    )(x)

    model = tf.keras.Model(inputs=inputs, outputs=outputs, name="coco_small_cnn")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=learning_rate),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=["accuracy"],
    )
    return model


class MacroF1EarlyStopping(tf.keras.callbacks.Callback):
    """Evaluate validation macro-F1 each epoch, keep best weights, and stop early."""

    def __init__(
        self,
        X_val: np.ndarray,
        y_val: np.ndarray,
        patience: int = 15,
        restore_best_weights: bool = True,
    ) -> None:
        super().__init__()
        self.X_val = X_val
        self.y_val = y_val
        self.patience = patience
        self.restore_best_weights = restore_best_weights
        self.best_f1 = -1.0
        self.best_loss = float("inf")
        self.best_epoch = 0
        self.wait = 0
        self.best_weights: list[np.ndarray] | None = None

    def on_epoch_end(self, epoch: int, logs: dict | None = None) -> None:
        logs = logs or {}
        probs = self.model.predict(self.X_val, verbose=0)
        preds = np.argmax(probs, axis=1)
        val_f1 = float(f1_score(self.y_val, preds, average="macro", zero_division=0))
        val_loss = float(logs.get("val_loss", float("inf")))
        logs["val_macro_f1"] = val_f1

        improved = (val_f1 > self.best_f1 + 1e-5) or (
            abs(val_f1 - self.best_f1) <= 1e-5 and val_loss < self.best_loss - 1e-5
        )
        if improved:
            self.best_f1 = val_f1
            self.best_loss = val_loss
            self.best_epoch = epoch + 1
            self.wait = 0
            self.best_weights = self.model.get_weights()
        else:
            self.wait += 1
            if self.wait >= self.patience:
                self.model.stop_training = True

    def on_train_end(self, logs: dict | None = None) -> None:
        if self.restore_best_weights and self.best_weights is not None:
            self.model.set_weights(self.best_weights)


def train_cnn(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    num_classes: int = 3,
    channels: tuple[int, int, int] = (8, 16, 32),
    dropout_rate: float = 0.15,
    learning_rate: float = 1e-3,
    batch_size: int = 32,
    epochs: int = 80,
    patience: int = 15,
    seed: int = 42,
    head: str = "gap",
    normalize_input: bool = False,
) -> tuple[tf.keras.Model, dict[str, list[float]]]:
    """Train the Small 2D CNN with class-weighted cross-entropy and val macro-F1 early stopping."""
    tf.keras.utils.set_random_seed(seed)

    model = build_small_cnn(
        input_shape=X_train.shape[1:],
        num_classes=num_classes,
        channels=channels,
        dropout_rate=dropout_rate,
        learning_rate=learning_rate,
        head=head,
        input_mean=float(X_train.mean()) if normalize_input else 0.0,
        input_std=max(float(X_train.std()), 1e-6) if normalize_input else 1.0,
    )
    class_weights = compute_balanced_class_weights(y_train, num_classes=num_classes)
    f1_cb = MacroF1EarlyStopping(X_val=X_val, y_val=y_val, patience=patience)

    history = model.fit(
        X_train,
        y_train,
        validation_data=(X_val, y_val),
        batch_size=batch_size,
        epochs=epochs,
        class_weight=class_weights,
        callbacks=[
            f1_cb,
            tf.keras.callbacks.ReduceLROnPlateau(
                monitor="val_loss", factor=0.5, patience=8, min_lr=1e-5
            ),
        ],
        verbose=0,
    )

    hist_dict = {k: [float(v) for v in vals] for k, vals in history.history.items()}
    return model, hist_dict

```

## src/coco/config.py

```python
"""Configuration loading and validation for the CoCo ML pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


CLASS_NAMES_3 = ("premature", "mature", "overmature")
CLASS_NAMES_2 = ("immature_or_mature", "overmature")

METADATA_COLUMNS = (
    "coconut_id",
    "variety",
    "label",
    "age_months",
    "water_ml",
    "meat_mm",
    "mic",
    "environment",
    "date",
)


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    pre_onset_ms: float = 10.0
    post_onset_ms: float = 190.0
    window_ms: float = 200.0
    highpass_hz: float = 80.0
    highpass_order: int = 4
    onset_method: str = "hybrid"  # "energy", "librosa", or "hybrid"
    energy_threshold_ratio: float = 0.15

    @property
    def window_samples(self) -> int:
        return int(round(self.sample_rate * self.window_ms / 1000.0))

    @property
    def pre_onset_samples(self) -> int:
        return int(round(self.sample_rate * self.pre_onset_ms / 1000.0))

    @property
    def post_onset_samples(self) -> int:
        return int(round(self.sample_rate * self.post_onset_ms / 1000.0))


@dataclass
class AugmentationConfig:
    enabled: bool = True
    copies_per_sample: int = 4
    time_shift_ms: float = 10.0
    snr_db_min: float = 20.0
    snr_db_max: float = 30.0
    gain_db_range: float = 3.0
    esc50_prob: float = 0.4


@dataclass
class FeatureConfig:
    n_mfcc: int = 20
    n_mels: int = 40
    n_fft: int = 512
    frame_ms: float = 25.0
    hop_ms: float = 10.0
    fmin: float = 80.0
    fmax: float | None = 8000.0
    target_frames: int = 20
    log_eps: float = 1e-6

    @property
    def win_length(self) -> int:
        return int(round(16000 * self.frame_ms / 1000.0))

    @property
    def hop_length(self) -> int:
        return int(round(16000 * self.hop_ms / 1000.0))


@dataclass
class SplitConfig:
    train_ratio: float = 0.70
    val_ratio: float = 0.15
    test_ratio: float = 0.15
    seed: int = 42


@dataclass
class TrainingConfig:
    num_classes: int = 3
    rf_n_estimators: int = 200
    svm_c: float = 1.0
    svm_gamma: str = "scale"
    cnn_channels: tuple[int, int, int] = (8, 16, 32)
    dropout_rate: float = 0.15
    learning_rate: float = 1e-3
    batch_size: int = 32
    epochs: int = 80
    early_stopping_patience: int = 15
    representative_samples: int = 200
    max_tflite_kb: float = 100.0
    max_quant_drop_pct: float = 2.0
    seed: int = 42


@dataclass
class PathsConfig:
    data_dir: str = "data"
    raw_dir: str = "data/raw"
    processed_dir: str = "data/processed"
    external_dir: str = "data/external"
    metadata_csv: str = "data/metadata.csv"
    esc50_dir: str = "data/external/esc50"
    artifacts_dir: str = "artifacts"
    reports_dir: str = "reports"


@dataclass
class PipelineConfig:
    audio: AudioConfig = field(default_factory=AudioConfig)
    augmentation: AugmentationConfig = field(default_factory=AugmentationConfig)
    features: FeatureConfig = field(default_factory=FeatureConfig)
    split: SplitConfig = field(default_factory=SplitConfig)
    training: TrainingConfig = field(default_factory=TrainingConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "PipelineConfig":
        with open(path, "r", encoding="utf-8") as f:
            raw: dict[str, Any] = yaml.safe_load(f) or {}

        cfg = cls()
        if "audio" in raw:
            cfg.audio = AudioConfig(**raw["audio"])
        if "augmentation" in raw:
            cfg.augmentation = AugmentationConfig(**raw["augmentation"])
        if "features" in raw:
            cfg.features = FeatureConfig(**raw["features"])
        if "split" in raw:
            cfg.split = SplitConfig(**raw["split"])
        if "training" in raw:
            t = dict(raw["training"])
            if "cnn_channels" in t:
                t["cnn_channels"] = tuple(t["cnn_channels"])
            cfg.training = TrainingConfig(**t)
        if "paths" in raw:
            cfg.paths = PathsConfig(**raw["paths"])
        return cfg

    def class_names(self) -> tuple[str, ...]:
        if self.training.num_classes == 2:
            return CLASS_NAMES_2
        return CLASS_NAMES_3

```

## src/coco/datasets.py

```python
"""Dataset loading, validation, and leakage-free fruit-level stratified splitting."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from coco.config import METADATA_COLUMNS, SplitConfig


def map_label_num_classes(label: int, num_classes: int) -> int:
    """Map 3-class label (0=premature, 1=mature, 2=overmature) to 3 or 2 classes."""
    if num_classes == 3:
        return int(label)
    if num_classes == 2:
        # 2-class fallback: premature/mature (0,1 -> 0) vs overmature (2 -> 1)
        return 0 if int(label) < 2 else 1
    raise ValueError(f"Unsupported num_classes={num_classes}; expected 2 or 3.")


def discover_dataset(
    metadata_csv: str | Path,
    raw_dir: str | Path,
    num_classes: int = 3,
) -> pd.DataFrame:
    """Load metadata.csv and resolve matching WAV files in data/raw/<coconut_id>/."""
    meta_path = Path(metadata_csv)
    raw_root = Path(raw_dir)
    if not meta_path.exists():
        raise FileNotFoundError(f"Metadata CSV not found: {meta_path}")

    df = pd.read_csv(meta_path)
    missing_cols = [c for c in METADATA_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"metadata.csv missing required columns: {missing_cols}")

    records: list[dict] = []
    has_filepath = "filepath" in df.columns
    has_tap_idx = "tap_idx" in df.columns

    for _, row in df.iterrows():
        coconut_id = str(row["coconut_id"])
        mic = str(row["mic"])
        mapped_label = map_label_num_classes(int(row["label"]), num_classes=num_classes)

        if has_filepath and pd.notna(row["filepath"]):
            wav_path = Path(str(row["filepath"]))
            if wav_path.exists():
                candidate_files = [wav_path]
            elif (raw_root.parent / wav_path).exists():
                candidate_files = [raw_root.parent / wav_path]
            elif (raw_root / wav_path).exists():
                candidate_files = [raw_root / wav_path]
            else:
                candidate_files = []
        elif has_tap_idx and pd.notna(row["tap_idx"]):
            tap_str = str(row["tap_idx"])
            p = raw_root / coconut_id / f"{tap_str}_{mic}.wav"
            if not p.exists():
                p = raw_root / coconut_id / f"{tap_str}.wav"
            candidate_files = [p] if p.exists() else []
        else:
            fruit_dir = raw_root / coconut_id
            if fruit_dir.exists():
                matched = sorted(fruit_dir.glob(f"*_{mic}.wav"))
                if not matched:
                    matched = sorted(fruit_dir.glob("*.wav"))
                candidate_files = matched
            else:
                candidate_files = []

        for wav in candidate_files:
            stem_parts = wav.stem.split("_", 1)
            tap_idx = stem_parts[0]
            rec = row.to_dict()
            rec["coconut_id"] = coconut_id
            rec["label"] = mapped_label
            rec["orig_label"] = int(row["label"])
            rec["mic"] = mic
            rec["tap_idx"] = str(row["tap_idx"]) if has_tap_idx and pd.notna(row["tap_idx"]) else tap_idx
            rec["filepath"] = str(wav)
            records.append(rec)

    if not records:
        raise RuntimeError(
            f"No WAV files matched metadata in {meta_path} under {raw_root}."
        )

    out = pd.DataFrame(records).drop_duplicates(subset=["filepath"]).reset_index(drop=True)
    return out


def group_stratified_split(
    df: pd.DataFrame,
    split_cfg: SplitConfig | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split samples strictly by coconut_id (fruit-level) with label stratification.

    Guarantees zero fruit overlap between train, val, and test splits, and ensures
    each class with >= 3 fruits receives at least 1 fruit in val and test.
    """
    cfg = split_cfg or SplitConfig()
    if abs((cfg.train_ratio + cfg.val_ratio + cfg.test_ratio) - 1.0) > 1e-5:
        raise ValueError("train_ratio + val_ratio + test_ratio must equal 1.0")

    fruit_df = (
        df.groupby("coconut_id", as_index=False)
        .agg({"label": "first"})
        .sort_values("coconut_id")
        .reset_index(drop=True)
    )

    rng = np.random.default_rng(cfg.seed)
    train_ids: list[str] = []
    val_ids: list[str] = []
    test_ids: list[str] = []

    for _, grp in fruit_df.groupby("label"):
        ids = grp["coconut_id"].to_numpy(dtype=str)
        rng.shuffle(ids)
        n = len(ids)

        if n == 1:
            train_ids.extend(ids.tolist())
        elif n == 2:
            train_ids.append(ids[0])
            test_ids.append(ids[1])
        else:
            n_val = max(1, int(round(n * cfg.val_ratio)))
            n_test = max(1, int(round(n * cfg.test_ratio)))
            while n_val + n_test >= n:
                if n_val >= n_test and n_val > 1:
                    n_val -= 1
                elif n_test > 1:
                    n_test -= 1
                else:
                    break
            n_train = n - n_val - n_test
            train_ids.extend(ids[:n_train].tolist())
            val_ids.extend(ids[n_train : n_train + n_val].tolist())
            test_ids.extend(ids[n_train + n_val :].tolist())

    train_set = set(train_ids)
    val_set = set(val_ids)
    test_set = set(test_ids)

    assert train_set.isdisjoint(val_set)
    assert train_set.isdisjoint(test_set)
    assert val_set.isdisjoint(test_set)

    train_df = df[df["coconut_id"].isin(train_set)].reset_index(drop=True)
    val_df = df[df["coconut_id"].isin(val_set)].reset_index(drop=True)
    test_df = df[df["coconut_id"].isin(test_set)].reset_index(drop=True)
    return train_df, val_df, test_df


def verify_no_group_leakage(splits: Iterable[pd.DataFrame]) -> None:
    """Raise AssertionError if any coconut_id appears in more than one split."""
    seen: set[str] = set()
    for part in splits:
        ids = set(part["coconut_id"].astype(str).tolist())
        overlap = seen & ids
        if overlap:
            raise AssertionError(f"Fruit leakage detected across splits: {sorted(overlap)[:5]}")
        seen |= ids

```

## src/coco/preprocessing.py

```python
"""Audio loading, filtering, onset detection, windowing, and normalization."""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt, sosfiltfilt

from coco.config import AudioConfig


def load_audio(path: str | Path, target_sr: int = 16000) -> tuple[np.ndarray, int]:
    """Load an audio file as mono float32 resampled to target_sr."""
    audio, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if audio.ndim == 2:
        audio = np.mean(audio, axis=1)
    audio = np.asarray(audio, dtype=np.float32)
    if sr != target_sr and audio.size > 0:
        audio = librosa.resample(audio, orig_sr=sr, target_sr=target_sr).astype(np.float32)
        sr = target_sr
    return audio, sr


def highpass_filter(
    signal: np.ndarray,
    sr: int = 16000,
    cutoff_hz: float = 80.0,
    order: int = 4,
) -> np.ndarray:
    """Apply a Butterworth high-pass filter to remove mains hum and wind rumble."""
    signal = np.asarray(signal, dtype=np.float32)
    if signal.size == 0 or cutoff_hz <= 0 or cutoff_hz >= sr * 0.5:
        return signal.copy()

    sos = butter(order, cutoff_hz / (0.5 * sr), btype="highpass", output="sos")
    # sosfiltfilt needs > 3 * (2 * num_sections + 1) samples (~27 for order 4)
    min_len = 3 * (2 * sos.shape[0] + 1) + 1
    if signal.size > min_len:
        filtered = sosfiltfilt(sos, signal)
    else:
        filtered = sosfilt(sos, signal)
    return np.asarray(filtered, dtype=np.float32)


def normalize_amplitude(signal: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    """Normalize waveform peak amplitude strictly into [-1.0, 1.0]."""
    signal = np.asarray(signal, dtype=np.float32)
    if signal.size == 0:
        return signal.copy()
    peak = float(np.max(np.abs(signal)))
    if peak <= eps:
        return np.zeros_like(signal, dtype=np.float32)
    return np.clip(signal / peak, -1.0, 1.0).astype(np.float32)


def _short_time_rms(signal: np.ndarray, frame_len: int, hop_len: int) -> np.ndarray:
    if signal.size < frame_len:
        return np.array([float(np.sqrt(np.mean(signal ** 2)))], dtype=np.float32)
    frames = librosa.util.frame(signal, frame_length=frame_len, hop_length=hop_len)
    return np.sqrt(np.mean(frames ** 2, axis=0) + 1e-12).astype(np.float32)


def detect_onset(
    signal: np.ndarray,
    sr: int = 16000,
    method: str = "hybrid",
    energy_threshold_ratio: float = 0.15,
) -> int:
    """Detect the tap onset sample index.

    Methods:
        - "energy": short-time RMS energy attack detection around dominant tap peak.
        - "librosa": librosa.onset.onset_detect with backtracking.
        - "hybrid": tries energy-refined dominant tap attack, falling back to librosa onset.
    """
    signal = np.asarray(signal, dtype=np.float32)
    if signal.size == 0:
        return 0

    frame_len = max(16, int(round(0.005 * sr)))  # 5 ms
    hop_len = max(8, int(round(0.001 * sr)))     # 1 ms

    if method == "librosa":
        onsets = librosa.onset.onset_detect(
            y=signal,
            sr=sr,
            hop_length=max(64, int(round(0.004 * sr))),
            backtrack=True,
            units="samples",
        )
        if len(onsets) > 0:
            return int(onsets[0])

    rms = _short_time_rms(signal, frame_len=frame_len, hop_len=hop_len)
    peak_frame = int(np.argmax(rms))
    peak_val = float(rms[peak_frame])
    if peak_val <= 1e-8:
        return 0

    thresh = max(1e-7, peak_val * energy_threshold_ratio)

    # Search for first prominent tap peak (>= 40% of global max RMS) in case of multiple taps
    prominent = np.where(rms >= 0.40 * peak_val)[0]
    target_peak = int(prominent[0]) if len(prominent) > 0 else peak_frame

    # Walk backward from target_peak to find leading attack edge
    onset_frame = target_peak
    while onset_frame > 0 and rms[onset_frame - 1] >= thresh:
        onset_frame -= 1

    onset_sample = onset_frame * hop_len

    if method == "hybrid":
        try:
            onsets = librosa.onset.onset_detect(
                y=signal,
                sr=sr,
                hop_length=max(64, int(round(0.004 * sr))),
                backtrack=True,
                units="samples",
            )
            if len(onsets) > 0:
                # Prefer librosa onset if it lies close to the energy attack (within 30 ms)
                diffs = np.abs(onsets - onset_sample)
                closest_idx = int(np.argmin(diffs))
                if diffs[closest_idx] <= int(0.03 * sr):
                    return int(onsets[closest_idx])
        except Exception:
            pass

    return int(onset_sample)


def extract_tap_window(
    signal: np.ndarray,
    sr: int = 16000,
    pre_ms: float = 10.0,
    post_ms: float = 190.0,
    onset_sample: int | None = None,
    method: str = "hybrid",
    energy_threshold_ratio: float = 0.15,
) -> np.ndarray:
    """Slice [-pre_ms, +post_ms] around detected tap onset, zero-padding at boundaries."""
    signal = np.asarray(signal, dtype=np.float32)
    pre_samples = int(round(sr * pre_ms / 1000.0))
    post_samples = int(round(sr * post_ms / 1000.0))
    target_len = pre_samples + post_samples

    if signal.size == 0:
        return np.zeros(target_len, dtype=np.float32)

    if onset_sample is None:
        onset_sample = detect_onset(
            signal,
            sr=sr,
            method=method,
            energy_threshold_ratio=energy_threshold_ratio,
        )

    start = onset_sample - pre_samples
    end = onset_sample + post_samples

    out = np.zeros(target_len, dtype=np.float32)
    src_start = max(0, start)
    src_end = min(signal.size, end)
    dst_start = src_start - start
    dst_end = dst_start + (src_end - src_start)
    if src_end > src_start:
        out[dst_start:dst_end] = signal[src_start:src_end]
    return out


def preprocess_waveform(
    signal: np.ndarray,
    sr: int = 16000,
    cfg: AudioConfig | None = None,
) -> np.ndarray:
    """Full preprocessing pipeline: resample -> 80 Hz HPF -> 200 ms onset window -> [-1, 1] norm."""
    cfg = cfg or AudioConfig()
    audio = np.asarray(signal, dtype=np.float32)
    if audio.ndim == 2:
        audio = np.mean(audio, axis=1)
    if sr != cfg.sample_rate and audio.size > 0:
        audio = librosa.resample(audio, orig_sr=sr, target_sr=cfg.sample_rate).astype(np.float32)

    filtered = highpass_filter(
        audio,
        sr=cfg.sample_rate,
        cutoff_hz=cfg.highpass_hz,
        order=cfg.highpass_order,
    )
    window = extract_tap_window(
        filtered,
        sr=cfg.sample_rate,
        pre_ms=cfg.pre_onset_ms,
        post_ms=cfg.post_onset_ms,
        method=cfg.onset_method,
        energy_threshold_ratio=cfg.energy_threshold_ratio,
    )
    return normalize_amplitude(window)


def preprocess_file(path: str | Path, cfg: AudioConfig | None = None) -> np.ndarray:
    """Load an audio file from disk and run full preprocessing."""
    cfg = cfg or AudioConfig()
    audio, sr = load_audio(path, target_sr=cfg.sample_rate)
    return preprocess_waveform(audio, sr=sr, cfg=cfg)

```

## src/coco/features.py

```python
"""Feature extraction: 80-dim MFCC+delta stats (baselines) and 40x20 log-mel (CNN)."""

from __future__ import annotations

import librosa
import numpy as np

from coco.config import FeatureConfig


def _fit_length(waveform: np.ndarray, target_len: int = 3200) -> np.ndarray:
    waveform = np.asarray(waveform, dtype=np.float32)
    if waveform.size == target_len:
        return waveform
    if waveform.size > target_len:
        return waveform[:target_len]
    out = np.zeros(target_len, dtype=np.float32)
    out[: waveform.size] = waveform
    return out


def extract_mfcc_features(
    waveform: np.ndarray,
    sr: int = 16000,
    cfg: FeatureConfig | None = None,
) -> np.ndarray:
    """Extract 20 MFCCs + 20 deltas, aggregated by mean and std -> 80-dim vector."""
    cfg = cfg or FeatureConfig()
    y = _fit_length(waveform, target_len=int(round(sr * 0.2)))
    win_length = int(round(sr * cfg.frame_ms / 1000.0))
    hop_length = int(round(sr * cfg.hop_ms / 1000.0))

    mfcc = librosa.feature.mfcc(
        y=y,
        sr=sr,
        n_mfcc=cfg.n_mfcc,
        n_fft=cfg.n_fft,
        win_length=win_length,
        hop_length=hop_length,
        fmin=cfg.fmin,
        fmax=cfg.fmax,
    )
    delta_width = min(9, mfcc.shape[1] if mfcc.shape[1] % 2 == 1 else max(3, mfcc.shape[1] - 1))
    delta = librosa.feature.delta(mfcc, width=delta_width)
    stacked = np.vstack([mfcc, delta])  # (40, T)

    mean = np.mean(stacked, axis=1)
    std = np.std(stacked, axis=1)
    return np.concatenate([mean, std], axis=0).astype(np.float32)


def extract_log_mel(
    waveform: np.ndarray,
    sr: int = 16000,
    cfg: FeatureConfig | None = None,
) -> np.ndarray:
    """Extract log-mel spectrogram with shape (40, 20) using 25 ms frames, 10 ms hop, 512 FFT."""
    cfg = cfg or FeatureConfig()
    y = _fit_length(waveform, target_len=int(round(sr * 0.2)))
    win_length = int(round(sr * cfg.frame_ms / 1000.0))
    hop_length = int(round(sr * cfg.hop_ms / 1000.0))

    mel = librosa.feature.melspectrogram(
        y=y,
        sr=sr,
        n_fft=cfg.n_fft,
        win_length=win_length,
        hop_length=hop_length,
        n_mels=cfg.n_mels,
        fmin=cfg.fmin,
        fmax=cfg.fmax,
        power=2.0,
        center=True,
    )
    log_mel = np.log(np.maximum(mel, 0.0) + cfg.log_eps).astype(np.float32)

    # Ensure exact (n_mels, target_frames) = (40, 20)
    frames = log_mel.shape[1]
    if frames >= cfg.target_frames:
        return log_mel[:, : cfg.target_frames]
    padded = np.full((cfg.n_mels, cfg.target_frames), np.log(cfg.log_eps), dtype=np.float32)
    padded[:, :frames] = log_mel
    return padded

```

## src/coco/augmentation.py

```python
"""Data augmentation utilities applied strictly to training waveforms."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from coco.config import AugmentationConfig
from coco.preprocessing import load_audio


def load_noise_bank(esc50_dir: str | Path, sr: int = 16000, max_clips: int = 120) -> list[np.ndarray]:
    """Load background noise WAV clips (e.g., ESC-50) if available on disk."""
    root = Path(esc50_dir)
    if not root.exists():
        return []

    wav_files = sorted(root.rglob("*.wav"))[:max_clips]
    clips: list[np.ndarray] = []
    for wav in wav_files:
        try:
            audio, _ = load_audio(wav, target_sr=sr)
            if audio.size >= int(0.2 * sr) and float(np.max(np.abs(audio))) > 1e-4:
                clips.append(audio)
        except Exception:
            continue
    return clips


def time_shift(
    waveform: np.ndarray,
    max_shift_ms: float = 10.0,
    sr: int = 16000,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Shift waveform in time by up to +-max_shift_ms with zero padding."""
    rng = rng or np.random.default_rng()
    max_samples = int(round(sr * max_shift_ms / 1000.0))
    if max_samples <= 0 or waveform.size == 0:
        return waveform.copy()

    shift = int(rng.integers(-max_samples, max_samples + 1))
    if shift == 0:
        return waveform.copy()

    out = np.zeros_like(waveform, dtype=np.float32)
    if shift > 0:
        out[shift:] = waveform[:-shift]
    else:
        out[:shift] = waveform[-shift:]
    return out


def add_noise_at_snr(
    waveform: np.ndarray,
    noise: np.ndarray | None,
    snr_db: float,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Mix white or external background noise into waveform at specified SNR (dB)."""
    rng = rng or np.random.default_rng()
    sig_rms = float(np.sqrt(np.mean(waveform ** 2)))
    if sig_rms <= 1e-8:
        return waveform.copy()

    if noise is None or noise.size == 0:
        noise_seg = rng.standard_normal(waveform.shape).astype(np.float32)
    else:
        if noise.size < waveform.size:
            reps = int(np.ceil(waveform.size / noise.size))
            noise_seg = np.tile(noise, reps)[: waveform.size]
        else:
            start = int(rng.integers(0, noise.size - waveform.size + 1))
            noise_seg = noise[start : start + waveform.size]

    noise_rms = float(np.sqrt(np.mean(noise_seg ** 2)))
    if noise_rms <= 1e-8:
        return waveform.copy()

    target_noise_rms = sig_rms / (10.0 ** (snr_db / 20.0))
    scaled_noise = noise_seg * (target_noise_rms / noise_rms)
    return (waveform + scaled_noise).astype(np.float32)


def change_gain(
    waveform: np.ndarray,
    gain_db: float,
) -> np.ndarray:
    """Scale waveform amplitude by gain_db and clip cleanly to [-1.0, 1.0]."""
    scale = 10.0 ** (gain_db / 20.0)
    return np.clip(waveform * scale, -1.0, 1.0).astype(np.float32)


def augment_waveform(
    waveform: np.ndarray,
    cfg: AugmentationConfig,
    sr: int = 16000,
    noise_bank: list[np.ndarray] | None = None,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Apply time shift (+-10 ms), noise (20-30 dB SNR), and gain change (+-3 dB)."""
    rng = rng or np.random.default_rng()
    out = time_shift(waveform, max_shift_ms=cfg.time_shift_ms, sr=sr, rng=rng)

    snr_db = float(rng.uniform(cfg.snr_db_min, cfg.snr_db_max))
    noise_clip = None
    if noise_bank and float(rng.random()) < cfg.esc50_prob:
        idx = int(rng.integers(0, len(noise_bank)))
        noise_clip = noise_bank[idx]
    out = add_noise_at_snr(out, noise=noise_clip, snr_db=snr_db, rng=rng)

    gain_db = float(rng.uniform(-cfg.gain_db_range, cfg.gain_db_range))
    out = change_gain(out, gain_db=gain_db)
    return np.clip(out, -1.0, 1.0).astype(np.float32)

```

## src/coco/evaluation.py

```python
"""Evaluation metrics, per-microphone reporting, and visualization plots."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    class_names: tuple[str, ...],
) -> dict[str, Any]:
    """Compute accuracy, macro-F1, confusion matrix, and per-class report."""
    labels = list(range(len(class_names)))
    acc = float(accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_true, y_pred, labels=labels, average="weighted", zero_division=0))
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    report = classification_report(
        y_true,
        y_pred,
        labels=labels,
        target_names=list(class_names),
        output_dict=True,
        zero_division=0,
    )
    return {
        "n_samples": int(len(y_true)),
        "accuracy": acc,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "confusion_matrix": cm.tolist(),
        "classification_report": report,
    }


def evaluate_by_mic(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    mics: pd.Series | np.ndarray,
    class_names: tuple[str, ...],
) -> dict[str, dict[str, Any]]:
    """Compute evaluation metrics separately for each microphone type."""
    mic_arr = np.asarray(mics, dtype=str)
    results: dict[str, dict[str, Any]] = {}
    for mic_name in sorted(np.unique(mic_arr)):
        mask = mic_arr == mic_name
        results[str(mic_name)] = compute_metrics(
            y_true[mask],
            y_pred[mask],
            class_names=class_names,
        )
    return results


def evaluate_fruit_level(
    coconut_ids: pd.Series | np.ndarray,
    y_true: np.ndarray,
    probs: np.ndarray,
    class_names: tuple[str, ...],
) -> dict[str, Any]:
    """Aggregate tap-level probabilities by coconut_id (mean probability voting)."""
    df_tmp = pd.DataFrame({"coconut_id": np.asarray(coconut_ids, dtype=str), "y_true": y_true})
    for c in range(probs.shape[1]):
        df_tmp[f"p_{c}"] = probs[:, c]
    grouped = df_tmp.groupby("coconut_id", as_index=False).mean(numeric_only=True)
    y_fruit = grouped["y_true"].round().astype(int).to_numpy()
    p_cols = [f"p_{c}" for c in range(probs.shape[1])]
    y_pred_fruit = np.argmax(grouped[p_cols].to_numpy(), axis=1)
    return compute_metrics(y_fruit, y_pred_fruit, class_names=class_names)


def plot_class_balance(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    class_names: tuple[str, ...],
    out_path: str | Path,
) -> None:
    """Plot sample and fruit counts per class across splits."""
    rows = []
    for split_name, split_df in [("train", train_df), ("val", val_df), ("test", test_df)]:
        for idx, cname in enumerate(class_names):
            sub = split_df[split_df["label"] == idx]
            rows.append(
                {
                    "split": split_name,
                    "class": cname,
                    "samples": len(sub),
                    "fruits": sub["coconut_id"].nunique(),
                }
            )
    plot_df = pd.DataFrame(rows)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    sns.barplot(data=plot_df, x="class", y="fruits", hue="split", ax=axes[0])
    axes[0].set_title("Fruit Count per Class & Split")
    axes[0].set_ylabel("Coconuts")

    sns.barplot(data=plot_df, x="class", y="samples", hue="split", ax=axes[1])
    axes[1].set_title("Tap Sample Count per Class & Split")
    axes[1].set_ylabel("Tap samples")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_sample_spectrograms(
    waveforms: dict[int, np.ndarray],
    log_mels: dict[int, np.ndarray],
    class_names: tuple[str, ...],
    sr: int,
    out_path: str | Path,
) -> None:
    """Plot representative preprocessed waveform and 40x20 log-mel per class."""
    n = len(class_names)
    fig, axes = plt.subplots(2, n, figsize=(4.5 * n, 6))
    if n == 1:
        axes = np.array([[axes[0]], [axes[1]]])

    for col, cname in enumerate(class_names):
        w = waveforms.get(col)
        m = log_mels.get(col)
        if w is not None:
            t_ms = np.arange(len(w)) / sr * 1000.0
            axes[0, col].plot(t_ms, w, linewidth=0.8)
            axes[0, col].set_ylim(-1.05, 1.05)
            axes[0, col].set_xlabel("Time (ms)")
            axes[0, col].set_ylabel("Amplitude")
        axes[0, col].set_title(f"{cname} - Waveform (200 ms)")

        if m is not None:
            im = axes[1, col].imshow(m, origin="lower", aspect="auto", cmap="magma")
            axes[1, col].set_xlabel("Frame (10 ms hop)")
            axes[1, col].set_ylabel("Mel band (40)")
            fig.colorbar(im, ax=axes[1, col], fraction=0.046, pad=0.04)
        axes[1, col].set_title(f"{cname} - Log-Mel (40x20)")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_training_history(history: dict[str, list[float]], out_path: str | Path) -> None:
    """Plot CNN training/validation loss and validation macro-F1 curves."""
    epochs = np.arange(1, len(history.get("loss", [])) + 1)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))

    axes[0].plot(epochs, history.get("loss", []), label="train_loss")
    if "val_loss" in history:
        axes[0].plot(epochs, history["val_loss"], label="val_loss")
    axes[0].set_title("Cross-Entropy Loss")
    axes[0].set_xlabel("Epoch")
    axes[0].legend()

    if "val_macro_f1" in history:
        axes[1].plot(epochs, history["val_macro_f1"], label="val_macro_f1", color="tab:green")
    if "val_accuracy" in history:
        axes[1].plot(epochs, history["val_accuracy"], label="val_accuracy", linestyle="--")
    axes[1].set_title("Validation Macro-F1 & Accuracy")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylim(0.0, 1.05)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_confusion_matrices(
    models_metrics: dict[str, dict[str, Any]],
    class_names: tuple[str, ...],
    out_path: str | Path,
) -> None:
    """Plot confusion matrices side-by-side for all evaluated models."""
    names = list(models_metrics.keys())
    fig, axes = plt.subplots(1, len(names), figsize=(4.5 * len(names), 4))
    if len(names) == 1:
        axes = [axes]

    for ax, mname in zip(axes, names):
        cm = np.array(models_metrics[mname]["confusion_matrix"])
        acc = models_metrics[mname]["accuracy"]
        f1 = models_metrics[mname]["macro_f1"]
        sns.heatmap(
            cm,
            annot=True,
            fmt="d",
            cmap="Blues",
            xticklabels=class_names,
            yticklabels=class_names,
            cbar=False,
            ax=ax,
        )
        ax.set_title(f"{mname}\nAcc={acc:.3f}, Macro-F1={f1:.3f}")
        ax.set_xlabel("Predicted")
        ax.set_ylabel("True")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_model_comparison(
    models_metrics: dict[str, dict[str, Any]],
    out_path: str | Path,
) -> None:
    """Plot test accuracy and macro-F1 comparison across baselines, CNN, and TFLite."""
    rows = []
    for name, m in models_metrics.items():
        rows.append({"model": name, "metric": "Accuracy", "score": m["accuracy"]})
        rows.append({"model": name, "metric": "Macro-F1", "score": m["macro_f1"]})
    df = pd.DataFrame(rows)

    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    sns.barplot(data=df, x="model", y="score", hue="metric", ax=ax)
    ax.axhline(0.85, color="red", linestyle="--", linewidth=1, label="Target 0.85")
    ax.set_ylim(0.0, 1.05)
    ax.set_title("Test Set Performance Comparison")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)

```

## src/coco/export_tflite.py

```python
"""TFLite float32 and full-integer int8 export, verification, and C-array generation."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import tensorflow as tf


def export_tflite_float32(model: tf.keras.Model, out_path: str | Path) -> Path:
    """Convert a Keras model to float32 TFLite flatbuffer."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    tflite_bytes = converter.convert()
    out.write_bytes(tflite_bytes)
    return out


def export_tflite_int8(
    model: tf.keras.Model,
    X_rep: np.ndarray,
    out_path: str | Path,
    num_rep_samples: int = 200,
    seed: int = 42,
) -> Path:
    """Convert a Keras model to full-integer int8 TFLite with representative dataset."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if num_rep_samples < 1 or len(X_rep) == 0:
        raise ValueError("Quantization needs at least one training calibration sample")
    if not np.isfinite(X_rep).all():
        raise ValueError("Calibration samples must be finite")
    rng = np.random.default_rng(seed)
    n = min(num_rep_samples, len(X_rep))
    indices = (
        rng.choice(len(X_rep), size=n, replace=False)
        if n < len(X_rep)
        else np.arange(n)
    )
    rep_data = X_rep[indices].astype(np.float32)

    def representative_dataset():
        for sample in rep_data:
            yield [sample[np.newaxis, ...]]

    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative_dataset
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    tflite_bytes = converter.convert()
    out.write_bytes(tflite_bytes)
    return out


def run_tflite_inference(
    tflite_path: str | Path,
    X: np.ndarray,
) -> tuple[np.ndarray, float]:
    """Run TFLite inference on X and return (dequantized_probs, avg_latency_ms)."""
    interpreter = tf.lite.Interpreter(model_path=str(tflite_path))
    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()[0]
    output_details = interpreter.get_output_details()[0]

    in_dtype = input_details["dtype"]
    in_scale, in_zp = input_details["quantization"]
    out_dtype = output_details["dtype"]
    out_scale, out_zp = output_details["quantization"]

    preds = []
    t0 = time.perf_counter()
    for sample in X:
        x_batch = sample[np.newaxis, ...].astype(np.float32)
        if in_dtype == np.int8:
            q = np.round(x_batch / in_scale + in_zp)
            x_in = np.clip(q, -128, 127).astype(np.int8)
        elif in_dtype == np.uint8:
            q = np.round(x_batch / in_scale + in_zp)
            x_in = np.clip(q, 0, 255).astype(np.uint8)
        else:
            x_in = x_batch

        interpreter.set_tensor(input_details["index"], x_in)
        interpreter.invoke()
        y_out = interpreter.get_tensor(output_details["index"])[0]

        if out_dtype in (np.int8, np.uint8) and out_scale > 0:
            y_float = (y_out.astype(np.float32) - out_zp) * out_scale
        else:
            y_float = y_out.astype(np.float32)
        preds.append(y_float)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    avg_ms = elapsed_ms / max(1, len(X))
    return np.asarray(preds, dtype=np.float32), float(avg_ms)


def inspect_tflite_model(tflite_path: str | Path) -> dict[str, Any]:
    """Inspect TFLite model tensors to estimate flash size and activation RAM upper bound."""
    interpreter = tf.lite.Interpreter(model_path=str(tflite_path))
    interpreter.allocate_tensors()

    total_activation_bytes = 0
    max_tensor_bytes = 0
    num_tensors = 0

    for detail in interpreter.get_tensor_details():
        num_tensors += 1
        shape = detail.get("shape", [])
        dtype = np.dtype(detail["dtype"])
        nbytes = (
            int(np.prod(shape)) * dtype.itemsize if len(shape) > 0 else dtype.itemsize
        )
        # Check whether tensor holds static model weights (constant buffer in flatbuffer)
        name = str(detail.get("name", ""))
        is_weight_or_const = any(
            tok in name.lower()
            for tok in ("pseudo_qconst", "const", "kernel", "bias", "readvariableop")
        )
        if not is_weight_or_const and len(shape) >= 2 and int(shape[0]) == 1:
            total_activation_bytes += nbytes
            max_tensor_bytes = max(max_tensor_bytes, nbytes)

    return {
        "file_bytes": Path(tflite_path).stat().st_size,
        "file_kb": round(Path(tflite_path).stat().st_size / 1024.0, 2),
        "num_tensors": num_tensors,
        "activation_upper_bound_kb": round(total_activation_bytes / 1024.0, 2),
        "largest_activation_kb": round(max_tensor_bytes / 1024.0, 2),
    }


def compare_keras_and_tflite(
    keras_probs: np.ndarray,
    tflite_probs: np.ndarray,
) -> dict[str, float]:
    """Compare Keras float outputs against TFLite outputs."""
    keras_preds = np.argmax(keras_probs, axis=1)
    tflite_preds = np.argmax(tflite_probs, axis=1)
    agreement = float(np.mean(keras_preds == tflite_preds))
    mae = float(np.mean(np.abs(keras_probs - tflite_probs)))
    max_abs_diff = float(np.max(np.abs(keras_probs - tflite_probs)))
    return {
        "prediction_agreement": agreement,
        "prob_mae": mae,
        "prob_max_abs_diff": max_abs_diff,
    }


def export_c_array(
    tflite_path: str | Path,
    header_path: str | Path,
    source_path: str | Path,
    symbol_name: str = "g_coco_model_data",
) -> dict[str, Any]:
    """Convert .tflite binary into C header/source arrays for ESP-IDF TFLite Micro."""
    data = Path(tflite_path).read_bytes()
    header = Path(header_path)
    source = Path(source_path)
    header.parent.mkdir(parents=True, exist_ok=True)
    source.parent.mkdir(parents=True, exist_ok=True)

    guard = f"{symbol_name.upper()}_H_"
    header_code = (
        f"#ifndef {guard}\n"
        f"#define {guard}\n\n"
        "#include <cstdint>\n\n"
        f"extern const unsigned char {symbol_name}[];\n"
        f"extern const unsigned int {symbol_name}_len;\n\n"
        f"#endif  // {guard}\n"
    )

    hex_lines = []
    for i in range(0, len(data), 12):
        chunk = ", ".join(f"0x{b:02x}" for b in data[i : i + 12])
        hex_lines.append(f"    {chunk}")
    bytes_body = ",\n".join(hex_lines)

    source_code = (
        f'#include "{header.name}"\n\n'
        f"alignas(16) const unsigned char {symbol_name}[] = {{\n"
        f"{bytes_body}\n"
        "};\n"
        f"const unsigned int {symbol_name}_len = {len(data)};\n"
    )

    header.write_text(header_code, encoding="utf-8")
    source.write_text(source_code, encoding="utf-8")
    return {"bytes": len(data), "kb": len(data) / 1024.0}

```

## src/coco/data_sources.py

```python
"""Public dataset download/parsing (Caladcad et al., ESC-50) and synthetic data generation."""

from __future__ import annotations

import concurrent.futures
import json
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import librosa
import numpy as np
import pandas as pd
import soundfile as sf

from coco.config import METADATA_COLUMNS


MENDELEY_CALADCAD_API = "https://data.mendeley.com/public-api/datasets/hxh8kd3snj"
ESC50_ZIP_URL = "https://github.com/karolpiczak/ESC-50/archive/refs/heads/master.zip"
_HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; CoCoResearch/1.0)"}


def parallel_range_download(
    url: str,
    dest_path: str | Path,
    num_workers: int = 12,
    chunk_size: int = 4 * 1024 * 1024,
) -> Path:
    """Download a file using parallel HTTP Range requests when supported by the server."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(url, method="HEAD", headers=_HTTP_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        final_url = resp.geturl()
        total_size = int(resp.headers.get("Content-Length", "0"))
        accept_ranges = resp.headers.get("Accept-Ranges", "").lower()

    if total_size <= 0 or accept_ranges != "bytes":
        get_req = urllib.request.Request(final_url, headers=_HTTP_HEADERS)
        with urllib.request.urlopen(get_req, timeout=120) as resp, open(dest, "wb") as f:
            while True:
                buf = resp.read(1024 * 1024)
                if not buf:
                    break
                f.write(buf)
        return dest

    ranges: list[tuple[int, int]] = []
    start = 0
    while start < total_size:
        end = min(total_size - 1, start + chunk_size - 1)
        ranges.append((start, end))
        start = end + 1

    tmp_path = dest.with_suffix(dest.suffix + ".part")
    with open(tmp_path, "wb") as f:
        f.truncate(total_size)

    def _fetch_range(byte_range: tuple[int, int]) -> None:
        s, e = byte_range
        r = urllib.request.Request(
            final_url,
            headers={**_HTTP_HEADERS, "Range": f"bytes={s}-{e}"},
        )
        with urllib.request.urlopen(r, timeout=120) as resp:
            data = resp.read()
        with open(tmp_path, "r+b") as fh:
            fh.seek(s)
            fh.write(data)

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as pool:
        list(pool.map(_fetch_range, ranges))

    tmp_path.replace(dest)
    return dest


def download_caladcad_xlsx(external_dir: str | Path = "data/external/caladcad") -> Path:
    """Download Caladcad et al. coconut_acoustic signals.xlsx from Mendeley Data."""
    out_dir = Path(external_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = out_dir / "coconut_acoustic_signals.xlsx"
    if xlsx_path.exists() and xlsx_path.stat().st_size > 100_000_000:
        return xlsx_path

    api_req = urllib.request.Request(MENDELEY_CALADCAD_API, headers=_HTTP_HEADERS)
    with urllib.request.urlopen(api_req, timeout=30) as resp:
        meta = json.loads(resp.read().decode("utf-8"))

    download_url = meta["files"][0]["content_details"]["download_url"]
    return parallel_range_download(download_url, xlsx_path, num_workers=12)


def download_esc50(esc50_dir: str | Path = "data/external/esc50") -> Path:
    """Download and extract ESC-50 audio directory for background noise augmentation."""
    target = Path(esc50_dir)
    target.mkdir(parents=True, exist_ok=True)
    if any(target.rglob("*.wav")):
        return target

    zip_path = target / "esc50.zip"
    parallel_range_download(ESC50_ZIP_URL, zip_path, num_workers=8)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.namelist():
            if member.endswith(".wav"):
                zf.extract(member, target)
    zip_path.unlink(missing_ok=True)
    return target


def _caladcad_label_code(code: str) -> int:
    c = str(code).strip().lower()
    if c in {"im", "premature", "immature", "0"}:
        return 0
    if c in {"m", "mature", "1"}:
        return 1
    if c in {"om", "overmature", "over_mature", "2"}:
        return 2
    raise ValueError(f"Unrecognized Caladcad label code: {code!r}")


def _col_ref_to_idx(ref: str) -> int:
    """Convert Excel cell reference (e.g. 'AA123') to 0-based column index."""
    col = 0
    for ch in ref:
        if "A" <= ch <= "Z":
            col = col * 26 + (ord(ch) - ord("A") + 1)
        elif "a" <= ch <= "z":
            col = col * 26 + (ord(ch) - ord("a") + 1)
        else:
            break
    return col - 1


def _parse_header_id_and_label(header_str: str) -> tuple[str, int] | None:
    """Parse column headers like 'c1_im', '106_om', 'c129_om' -> ('CAL-001', 0)."""
    text = header_str.strip()
    if "_" not in text:
        return None
    cid, code = text.rsplit("_", 1)
    code_l = code.lower()
    if code_l not in {"im", "m", "om"}:
        return None
    norm_id = cid.lstrip("cC")
    if norm_id.isdigit():
        norm_id = f"{int(norm_id):03d}"
    return f"CAL-{norm_id}", _caladcad_label_code(code_l)


def parse_caladcad_xlsx_to_raw(
    xlsx_path: str | Path,
    raw_dir: str | Path = "data/raw",
    metadata_csv: str | Path = "data/metadata.csv",
    orig_sr: int = 44100,
    target_sr: int = 16000,
) -> pd.DataFrame:
    """Parse Caladcad et al. Excel workbook into data/raw/<coconut_id>/<tap_idx>_<mic>.wav + metadata.csv.

    Uses streaming C-backed XML parsing over the xlsx archive for fast extraction of
    the 132,300-sample x 127-column x 3-sheet waveforms (~50M cells).
    """
    import xml.etree.ElementTree as ET

    raw_root = Path(raw_dir)
    raw_root.mkdir(parents=True, exist_ok=True)
    Path(metadata_csv).parent.mkdir(parents=True, exist_ok=True)

    rows_meta: list[dict[str, Any]] = []
    sheet_to_tap = {"ridge a": 1, "ridge b": 2, "ridge c": 3}

    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    with zipfile.ZipFile(str(xlsx_path), "r") as zf:
        # 1. Load shared strings
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            with zf.open("xl/sharedStrings.xml") as f:
                for event, elem in ET.iterparse(f, events=("end",)):
                    if elem.tag == f"{{{ns_main}}}si":
                        txt = "".join(t.text or "" for t in elem.iter(f"{{{ns_main}}}t"))
                        shared_strings.append(txt)
                        elem.clear()

        # 2. Map sheet name -> zip path
        rel_map: dict[str, str] = {}
        with zf.open("xl/_rels/workbook.xml.rels") as f:
            tree = ET.parse(f)
            for rel in tree.getroot():
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "").lstrip("/")
                if not target.startswith("xl/"):
                    target = f"xl/{target}"
                rel_map[rid] = target

        sheets: list[tuple[str, str]] = []
        with zf.open("xl/workbook.xml") as f:
            tree = ET.parse(f)
            for sh in tree.getroot().iter(f"{{{ns_main}}}sheet"):
                name = sh.attrib.get("name", "")
                rid = sh.attrib.get(f"{{{ns_rel}}}id", "")
                if rid in rel_map:
                    sheets.append((name, rel_map[rid]))

        # 3. Stream each sheet
        tag_row = f"{{{ns_main}}}row"
        tag_c = f"{{{ns_main}}}c"
        tag_v = f"{{{ns_main}}}v"

        for sheet_name, xml_path in sheets:
            tap_idx = sheet_to_tap.get(sheet_name.strip().lower(), 1)
            col_meta: dict[int, tuple[str, int]] = {}
            col_buffers: dict[int, list[float]] = {}
            header_parsed = False

            with zf.open(xml_path) as f:
                current_row: dict[int, tuple[str, str]] = {}
                for event, elem in ET.iterparse(f, events=("end",)):
                    if elem.tag == tag_c:
                        ref = elem.attrib.get("r", "")
                        ctype = elem.attrib.get("t", "")
                        v_elem = elem.find(tag_v)
                        val_text = v_elem.text if (v_elem is not None and v_elem.text is not None) else ""
                        if ref:
                            cidx = _col_ref_to_idx(ref)
                            current_row[cidx] = (ctype, val_text)
                    elif elem.tag == tag_row:
                        r_num = int(elem.attrib.get("r", "0"))
                        if r_num == 1 and not header_parsed:
                            for cidx, (ctype, val_text) in current_row.items():
                                s = (
                                    shared_strings[int(val_text)]
                                    if ctype == "s" and val_text.isdigit()
                                    else val_text
                                )
                                parsed = _parse_header_id_and_label(s)
                                if parsed is not None:
                                    col_meta[cidx] = parsed
                                    col_buffers[cidx] = []
                            header_parsed = True
                        else:
                            for cidx, buf in col_buffers.items():
                                cell = current_row.get(cidx)
                                if cell is not None and cell[1] != "":
                                    try:
                                        buf.append(float(cell[1]))
                                    except ValueError:
                                        pass
                        current_row.clear()
                        elem.clear()

            for cidx in sorted(col_meta.keys()):
                coconut_id, label = col_meta[cidx]
                vals = col_buffers[cidx]
                if len(vals) < 100:
                    continue
                sig = np.asarray(vals, dtype=np.float32)
                _write_caladcad_wav(
                    sig=sig,
                    orig_sr=orig_sr,
                    target_sr=target_sr,
                    raw_root=raw_root,
                    coconut_id=coconut_id,
                    tap_idx=tap_idx,
                    label=label,
                    rows_meta=rows_meta,
                )

    meta_df = pd.DataFrame(rows_meta)
    if meta_df.empty:
        raise RuntimeError(f"Could not parse waveform signals from {xlsx_path}")

    ordered = list(METADATA_COLUMNS) + ["tap_idx", "filepath"]
    meta_df = meta_df[ordered]
    meta_df.to_csv(metadata_csv, index=False)
    return meta_df


def _write_caladcad_wav(
    sig: np.ndarray,
    orig_sr: int,
    target_sr: int,
    raw_root: Path,
    coconut_id: str,
    tap_idx: int,
    label: int,
    rows_meta: list[dict[str, Any]],
) -> None:
    sig = sig - float(np.mean(sig))
    peak = float(np.max(np.abs(sig)))
    if peak > 1e-8:
        sig = sig / peak
    if orig_sr != target_sr:
        sig = librosa.resample(sig, orig_sr=orig_sr, target_sr=target_sr).astype(np.float32)

    fruit_dir = raw_root / coconut_id
    fruit_dir.mkdir(parents=True, exist_ok=True)
    mic = "condenser"
    wav_path = fruit_dir / f"{tap_idx}_{mic}.wav"
    sf.write(str(wav_path), sig, target_sr, subtype="PCM_16")

    age_map = {0: 7.0, 1: 9.0, 2: 11.5}
    water_map = {0: 420, 1: 310, 2: 140}
    meat_map = {0: 3.2, 1: 7.5, 2: 12.0}
    rows_meta.append(
        {
            "coconut_id": coconut_id,
            "variety": "tall",
            "label": label,
            "age_months": age_map[label],
            "water_ml": water_map[label],
            "meat_mm": meat_map[label],
            "mic": mic,
            "environment": "indoor",
            "date": "2023-04-01",
            "tap_idx": tap_idx,
            "filepath": str(wav_path),
        }
    )


def generate_synthetic_dataset(
    raw_dir: str | Path = "data/raw",
    metadata_csv: str | Path = "data/metadata.csv",
    n_fruits_per_class: int = 50,
    taps_per_fruit: int = 10,
    sr: int = 16000,
    seed: int = 42,
    include_piezo: bool = True,
) -> pd.DataFrame:
    """Generate a realistic physics-inspired coconut tapping dataset (150 fruits x 10 taps).

    Models damped cavity resonances + husk transient + realistic indoor/field noise +
    INMP441 vs piezo sensor transfer differences across premature / mature / overmature classes.
    """
    rng = np.random.default_rng(seed)
    raw_root = Path(raw_dir)
    raw_root.mkdir(parents=True, exist_ok=True)
    Path(metadata_csv).parent.mkdir(parents=True, exist_ok=True)

    # Physical modal frequencies (Hz) & damping (1/s) by maturity:
    # Premature: high water, thin flesh -> higher fundamental cavity pitch, faster damping
    # Mature: balanced water & firm endosperm -> clear mid-band harmonic modes
    # Overmature: lower water, air gap + thick hard shell -> sharper high overtone + hollow lower mode
    class_profiles = {
        0: {"f1": (480.0, 45.0), "f2": (960.0, 80.0), "f3": (1750.0, 140.0), "tau": (0.022, 0.005), "age": (7.2, 0.5), "water": (430, 45), "meat": (3.0, 0.8)},
        1: {"f1": (360.0, 35.0), "f2": (760.0, 65.0), "f3": (1420.0, 110.0), "tau": (0.036, 0.006), "age": (9.2, 0.6), "water": (310, 40), "meat": (7.2, 1.0)},
        2: {"f1": (275.0, 30.0), "f2": (610.0, 55.0), "f3": (2250.0, 180.0), "tau": (0.052, 0.008), "age": (11.6, 0.7), "water": (140, 45), "meat": (12.2, 1.2)},
    }

    duration_s = 0.50
    n_samples = int(round(sr * duration_s))
    t_grid = np.arange(n_samples, dtype=np.float32) / sr

    rows: list[dict[str, Any]] = []
    fruit_counter = 1

    for label, prof in class_profiles.items():
        for _ in range(n_fruits_per_class):
            variety = "xiem" if rng.random() < 0.55 else "ta"
            prefix = "XM" if variety == "xiem" else "BT"
            coconut_id = f"{prefix}-{fruit_counter:03d}"
            fruit_counter += 1

            variety_shift = 1.04 if variety == "xiem" else 0.96
            fruit_f1 = rng.normal(*prof["f1"]) * variety_shift
            fruit_f2 = rng.normal(*prof["f2"]) * variety_shift
            fruit_f3 = rng.normal(*prof["f3"]) * variety_shift
            fruit_tau = max(0.012, rng.normal(*prof["tau"]))

            age_months = round(float(max(5.5, rng.normal(*prof["age"]))), 1)
            water_ml = int(max(30, rng.normal(*prof["water"])))
            meat_mm = round(float(max(1.0, rng.normal(*prof["meat"]))), 1)
            env = "indoor" if rng.random() < 0.5 else "field"

            fruit_dir = raw_root / coconut_id
            fruit_dir.mkdir(parents=True, exist_ok=True)

            for tap_idx in range(1, taps_per_fruit + 1):
                mic = "piezo" if (include_piezo and tap_idx > taps_per_fruit - 3) else "inmp441"
                onset_s = float(rng.uniform(0.08, 0.16))
                dt = np.maximum(0.0, t_grid - onset_s)
                active = (t_grid >= onset_s).astype(np.float32)

                f1 = fruit_f1 * float(rng.uniform(0.97, 1.03))
                f2 = fruit_f2 * float(rng.uniform(0.97, 1.03))
                f3 = fruit_f3 * float(rng.uniform(0.96, 1.04))
                tau = fruit_tau * float(rng.uniform(0.90, 1.10))

                # Impact transient + damped shell-cavity modes
                strike = np.exp(-dt / 0.0025) * rng.normal(0.0, 0.35, size=n_samples)
                modes = (
                    0.55 * np.sin(2 * np.pi * f1 * dt + rng.uniform(0, 2 * np.pi)) * np.exp(-dt / tau)
                    + 0.35 * np.sin(2 * np.pi * f2 * dt + rng.uniform(0, 2 * np.pi)) * np.exp(-dt / (tau * 0.75))
                    + 0.22 * np.sin(2 * np.pi * f3 * dt + rng.uniform(0, 2 * np.pi)) * np.exp(-dt / (tau * 0.45))
                )
                sig = active * (strike + modes)

                # Sensor coloration: piezo emphasizes mechanical modes and suppresses air wind
                if mic == "piezo":
                    sig = sig + 0.15 * active * np.sin(2 * np.pi * (f1 * 1.5) * dt) * np.exp(-dt / (tau * 0.6))
                    noise_level = 0.015 if env == "indoor" else 0.025
                else:
                    # INMP441 in field includes slight 50 Hz mains / wind rumble + ambient noise
                    hum = 0.04 * np.sin(2 * np.pi * 50.0 * t_grid)
                    wind = 0.03 * np.sin(2 * np.pi * rng.uniform(15.0, 45.0) * t_grid) if env == "field" else 0.0
                    sig = sig + hum + wind
                    noise_level = 0.020 if env == "indoor" else 0.055

                sig = sig + rng.normal(0.0, noise_level, size=n_samples)
                peak = float(np.max(np.abs(sig)))
                if peak > 1e-8:
                    sig = 0.85 * sig / peak

                wav_path = fruit_dir / f"{tap_idx}_{mic}.wav"
                sf.write(str(wav_path), sig.astype(np.float32), sr, subtype="PCM_16")

                rows.append(
                    {
                        "coconut_id": coconut_id,
                        "variety": variety,
                        "label": label,
                        "age_months": age_months,
                        "water_ml": water_ml,
                        "meat_mm": meat_mm,
                        "mic": mic,
                        "environment": env,
                        "date": "2026-11-20",
                        "tap_idx": tap_idx,
                        "filepath": str(wav_path),
                    }
                )

    df = pd.DataFrame(rows)
    # Keep standard proposal columns first, plus tap_idx and filepath
    ordered = list(METADATA_COLUMNS) + ["tap_idx", "filepath"]
    df = df[ordered]
    df.to_csv(metadata_csv, index=False)
    return df

```

## firmware/esp32s3_robust/frontend.h

```cpp
#pragma once
#include <cmath>
#include <algorithm>
#include <cstring>
#include "assets.h"
namespace coco_robust {
struct DspWork {float fft[2048];float power[513];};
inline bool logMel(const float* input,float* output,DspWork& w) {
  if(!input||!output)return false;float peak=0;for(unsigned i=0;i<3200;++i){if(!std::isfinite(input[i]))return false;peak=std::max(peak,std::abs(input[i]));}if(peak<=1e-8f)return false;
  for(unsigned t=0;t<10;++t) {
    for(int n=0;n<1024;++n){int i=int(t*320)-512+n;w.fft[2*n]=(i>=0&&i<3200?input[i]:0.0f)*kWindow[n];w.fft[2*n+1]=0;}
    for(unsigned i=1,j=0;i<1024;++i){unsigned bit=512;for(;j&bit;bit>>=1)j^=bit;j^=bit;if(i<j){std::swap(w.fft[2*i],w.fft[2*j]);std::swap(w.fft[2*i+1],w.fft[2*j+1]);}}
    for(unsigned len=2;len<=1024;len<<=1){unsigned half=len/2,step=1024/len;
      for(unsigned start=0;start<1024;start+=len)for(unsigned j=0;j<half;++j){unsigned a=2*(start+j),b=2*(start+j+half),tw=2*j*step;
        float re=w.fft[b]*kTwiddle[tw]-w.fft[b+1]*kTwiddle[tw+1];float im=w.fft[b]*kTwiddle[tw+1]+w.fft[b+1]*kTwiddle[tw];float ar=w.fft[a],ai=w.fft[a+1];w.fft[a]=ar+re;w.fft[a+1]=ai+im;w.fft[b]=ar-re;w.fft[b+1]=ai-im;}}
    for(unsigned k=0;k<513;++k)w.power[k]=w.fft[2*k]*w.fft[2*k]+w.fft[2*k+1]*w.fft[2*k+1];
    for(unsigned m=0;m<64;++m){float sum=0;for(unsigned k=0;k<513;++k)sum+=kMel[m*513+k]*w.power[k];if(!std::isfinite(sum))return false;float v=std::log(std::max(0.0f,sum)+1e-6f);if(!std::isfinite(v))return false;output[m*10+t]=v;}
  }return true;
}
}

```

## firmware/esp32s3_robust/esp32s3_robust.ino

```cpp
#include <Arduino.h>
#include <algorithm>
#include <cmath>
#include <memory>
#include "esp_heap_caps.h"
#include "esp_ota_ops.h"
#include "esp_timer.h"
#include "miniz.h"
#include "mbedtls/sha256.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "assets.h"
#include "frontend.h"
#include "verification_fixture.h" // generated externally; contains public-data cut windows, never commit raw audio
using namespace coco_robust;
using Buffer=std::unique_ptr<uint8_t,decltype(&heap_caps_free)>;
constexpr size_t kArena=256*1024;
void setup(){
 Serial.begin(115200);delay(3000);setCpuFrequencyMhz(240);
 auto* part=esp_ota_get_running_partition();
 Serial.printf("ROBUST_BEGIN chip=%s rev=%d efuse_mac_raw=%012llx flash=%u psram=%u cpu=%d app_partition=%u app_bytes=%u\n",ESP.getChipModel(),ESP.getChipRevision(),(unsigned long long)ESP.getEfuseMac(),ESP.getFlashChipSize(),ESP.getPsramSize(),getCpuFrequencyMhz(),part?unsigned(part->size):0,ESP.getSketchSize());
 Buffer modelBytes(static_cast<uint8_t*>(heap_caps_malloc(kRawModelSize,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 Buffer arena(static_cast<uint8_t*>(heap_caps_malloc(kArena,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 Buffer dspBytes(static_cast<uint8_t*>(heap_caps_malloc(sizeof(DspWork),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 Buffer featBytes(static_cast<uint8_t*>(heap_caps_malloc(640*sizeof(float),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);
 if(!modelBytes||!arena||!dspBytes||!featBytes){Serial.println("FAIL alloc");return;}
 std::unique_ptr<tinfl_decompressor,decltype(&heap_caps_free)> inflater(static_cast<tinfl_decompressor*>(heap_caps_malloc(sizeof(tinfl_decompressor),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),heap_caps_free);
 if(!inflater){Serial.println("FAIL inflater_alloc");return;}tinfl_init(inflater.get());size_t consumed=kModelBlobSize,written=kRawModelSize;auto status=tinfl_decompress(inflater.get(),kModelBlob,&consumed,modelBytes.get(),modelBytes.get(),&written,TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
 if(status!=TINFL_STATUS_DONE||written!=kRawModelSize||consumed!=kModelBlobSize){Serial.println("FAIL decompress");return;}
 uint8_t sha[32];mbedtls_sha256(modelBytes.get(),kRawModelSize,sha,0);bool match=memcmp(sha,kModelSha,32)==0;
 Serial.print("MODEL_SHA256 ");for(unsigned i=0;i<32;++i)Serial.printf("%02x",sha[i]);Serial.printf(" match=%d raw=%u packed=%u\n",match,kRawModelSize,kModelBlobSize);if(!match){Serial.println("FAIL hash");return;}
 inflater.reset();tflite::MicroMutableOpResolver<13> resolver;
 resolver.AddMul();resolver.AddAdd();resolver.AddConv2D();resolver.AddMaxPool2D();resolver.AddAveragePool2D();resolver.AddShape();resolver.AddStridedSlice();resolver.AddPack();resolver.AddReshape();resolver.AddFullyConnected();resolver.AddSoftmax();resolver.AddMean();resolver.AddDequantize();
 auto* model=tflite::GetModel(modelBytes.get());if(model->version()!=TFLITE_SCHEMA_VERSION){Serial.println("FAIL schema");return;}
 tflite::MicroInterpreter it(model,resolver,arena.get(),kArena);if(it.AllocateTensors()!=kTfLiteOk){Serial.println("FAIL AllocateTensors");return;}
 auto* input=it.input(0);auto* output=it.output(0);
 if(input->type!=kTfLiteFloat32||output->type!=kTfLiteFloat32||input->bytes!=2560||output->bytes!=12){Serial.println("FAIL types_shape");return;}
 Serial.printf("ALLOC arena_reserve=%u arena_used=%u free_internal=%u free_psram=%u dsp_bytes=%u stack_free=%u\n",unsigned(kArena),unsigned(it.arena_used_bytes()),heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),unsigned(sizeof(DspWork)),unsigned(uxTaskGetStackHighWaterMark(nullptr)));
 auto& dsp=*reinterpret_cast<DspWork*>(dspBytes.get());float* feat=reinterpret_cast<float*>(featBytes.get());
 {Buffer badBytes(static_cast<uint8_t*>(heap_caps_malloc(3200*sizeof(float),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)),heap_caps_free);if(!badBytes){Serial.println("FAIL fault_buffer_alloc");return;}float* bad=reinterpret_cast<float*>(badBytes.get());memset(bad,0,3200*sizeof(float));bool silence=!logMel(bad,feat,dsp);bad[0]=NAN;bool nan=!logMel(bad,feat,dsp);bool null=!logMel(nullptr,feat,dsp);Serial.printf("FAULTS no_signal_rejected=%d nan_rejected=%d null_rejected=%d\n",silence,nan,null);if(!silence||!nan||!null){Serial.println("FAIL dsp_guard");return;}}
 unsigned failures=0,classFail=0;float maxFeature=0,maxScore=0;uint32_t dsps[kCount]={},invokes[kCount]={};
 for(unsigned i=0;i<kCount;++i){
  int64_t start=esp_timer_get_time();bool ok=logMel(kPcm[i],feat,dsp);dsps[i]=uint32_t(esp_timer_get_time()-start);if(!ok){Serial.println("FAIL dsp_vector");return;}float fe=0;for(unsigned j=0;j<640;++j)fe=std::max(fe,std::abs(feat[j]-kFeatures[i][j]));maxFeature=std::max(maxFeature,fe);
  memcpy(input->data.f,feat,2560);start=esp_timer_get_time();auto code=it.Invoke();invokes[i]=uint32_t(esp_timer_get_time()-start);if(code!=kTfLiteOk){Serial.println("FAIL invoke");return;}
  float error=0;int pred=0,expected=0;
  for(unsigned c=0;c<3;++c){if(!std::isfinite(output->data.f[c])){Serial.println("FAIL nonfinite_output");return;}error=std::max(error,std::abs(output->data.f[c]-kScores[i][c]));if(output->data.f[c]>output->data.f[pred])pred=c;if(kScores[i][c]>kScores[i][expected])expected=c;}
  if(error>1e-4f)++failures;if(pred!=expected)++classFail;maxScore=std::max(maxScore,error);
  Serial.printf("VECTOR i=%u pred=%d expected=%d feature_error=%.9f score_error=%.9f dsp_us=%u invoke_us=%u\n",i,pred,expected,fe,error,dsps[i],invokes[i]);
 }
 uint32_t times[30];for(unsigned i=0;i<30;++i){memcpy(input->data.f,kFeatures[i%kCount],2560);int64_t begin=esp_timer_get_time();if(it.Invoke()!=kTfLiteOk)++failures;times[i]=uint32_t(esp_timer_get_time()-begin);for(unsigned c=0;c<3;++c)if(!std::isfinite(output->data.f[c])||std::abs(output->data.f[c]-kScores[i%kCount][c])>1e-4f)++failures;Serial.printf("BENCH i=%u invoke_us=%u\n",i,times[i]);}
 std::sort(times,times+30);std::sort(dsps,dsps+kCount);std::sort(invokes,invokes+kCount);
 Serial.printf("ROBUST_TEST n=%u failures=%u class_failures=%u max_feature_error=%.9f max_score_error=%.9f dsp_median_us=%u invoke_median_us=%u invoke_p95_us=%u bench30_median_us=%u bench30_p95_us=%u free_internal=%u free_psram=%u stack_free=%u\n",kCount,failures,classFail,maxFeature,maxScore,dsps[kCount/2],invokes[kCount/2],invokes[(kCount*95)/100],times[15],times[28],heap_caps_get_free_size(MALLOC_CAP_INTERNAL),heap_caps_get_free_size(MALLOC_CAP_SPIRAM),unsigned(uxTaskGetStackHighWaterMark(nullptr)));
 Serial.println(failures==0&&classFail==0?"ROBUST_READY":"ROBUST_FAILED");
}
void loop(){delay(1000);}

```

## firmware/esp32s3_robust/build-windows.ps1

```powershell
$ErrorActionPreference = 'Continue'
$cli = Join-Path $env:USERPROFILE 'tools\arduino-cli\arduino-cli.exe'
$sketch = Join-Path $env:USERPROFILE 'CoCo-robust\esp32s3_robust'
$build = Join-Path $env:USERPROFILE 'CoCo-robust\build'
$log = Join-Path $env:USERPROFILE 'CoCo-robust\compile.txt'
$fqbn = 'esp32:esp32:esp32s3:CPUFreq=240,USBMode=hwcdc,CDCOnBoot=cdc,FlashSize=16M,PSRAM=opi,FlashMode=qio,PartitionScheme=custom'
& $cli compile --fqbn $fqbn --build-property 'compiler.cpp.extra_flags=-ffp-contract=off' --build-path $build --output-dir $build $sketch *> $log
$result = $LASTEXITCODE
Get-Content $log -Tail 35
exit $result

```

## tests/test_robust_research.py

```python
"""Tests for missed impacts and unequal ridge counts in the new research path."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from prepare_robust_audio import event_offsets,feature
from research_robust_models import fruit_probs

def test_detector_retains_two_distinct_impacts():
    x=np.zeros(16000,np.float32)
    t=np.arange(1600)/16000
    pulse=(np.sin(2*np.pi*5000*t)*np.exp(-t/.012)).astype(np.float32)
    x[1600:3200]+=pulse;x[9600:11200]+=.7*pulse
    offsets=event_offsets(x)
    assert any(abs(p-1600)<320 for p in offsets)
    assert any(abs(p-9600)<320 for p in offsets)

def test_ridge_balance_prevents_many_events_overruling_other_ridges():
    f=np.array(['a']*7);r=np.array(['A']*5+['B','C'])
    p=np.array([[.9,.05,.05]]*5+[[.05,.9,.05]]*2)
    ids,out=fruit_probs(f,r,p)
    assert ids.tolist()==['a']
    assert out.argmax(1).tolist()==[1]

def test_32k_features_retain_high_frequency_response():
    t=np.arange(6400)/32000
    x=(np.sin(2*np.pi*11000*t)*np.exp(-t/.04)).astype(np.float32)
    m=feature(x,32000)
    assert m.shape==(64,20) and np.isfinite(m).all()
    assert int(m.mean(1).argmax())>40

```

## tests/test_robust_frontend.py

```python
import numpy as np
import pytest
from coco.robust_frontend import highband_frames,logmel_window

def test_no_silent_upsampling_for_highband_model():
    with pytest.raises(ValueError,match='>=32kHz'):
        highband_frames(np.ones(16000,np.float32),16000)

def test_no_prediction_input_from_silence_or_nonfinite_data():
    with pytest.raises(ValueError,match='No signal'):
        highband_frames(np.zeros(32000,np.float32),32000)
    x=np.ones(32000,np.float32);x[100]=np.nan
    with pytest.raises(ValueError,match='finite'):
        highband_frames(x,32000)

def test_100ms_contract_and_unsupported_window_rejected():
    x=np.zeros(3200,np.float32);x[320]=1
    y=logmel_window(x)
    assert y.shape==(64,10) and y.dtype==np.float32 and np.isfinite(y).all()
    with pytest.raises(ValueError,match='100ms or200ms'):
        logmel_window(np.zeros(9600,np.float32))

```

## tests/firmware/robust_dsp_test.cpp

```cpp
#include <fstream>
#include <iostream>
#include <cmath>
#include "frontend.h"
int main(int argc,char** argv){
 if(argc!=2)return 2;std::ifstream f(argv[1],std::ios::binary);uint32_t n=0;f.read(reinterpret_cast<char*>(&n),4);if(!f||n!=54)return 3;
 coco_robust::DspWork work{};float pcm[3200],expected[640],actual[640],error=0;
 for(unsigned i=0;i<n;++i){f.read(reinterpret_cast<char*>(pcm),sizeof(pcm));f.read(reinterpret_cast<char*>(expected),sizeof(expected));if(!f||!coco_robust::logMel(pcm,actual,work))return 4;for(unsigned j=0;j<640;++j)error=std::max(error,std::abs(actual[j]-expected[j]));}
 pcm[0]=NAN;if(coco_robust::logMel(pcm,actual,work)){std::cout<<"FAIL nonfinite input accepted\n";return 5;}
 std::fill(pcm,pcm+3200,0.0f);if(coco_robust::logMel(pcm,actual,work)||coco_robust::logMel(nullptr,actual,work)||coco_robust::logMel(pcm,nullptr,work))return 6;
 std::cout<<"NATIVE_DSP n="<<n<<" max_error="<<error<<"\n";return error<=2e-4f?0:1;
}

```

## PROTOCOL.md

# Robustness research protocol — 12/12/2026

Authorization: user explicitly asks research, training and additional data. Target remains offline ESP32-S3, float32. Windows/WSL CUDA only. Baselines kept immutable. No physical microphone is attached.

## Fixed evaluation design

- Development109 fruit IDs (108 duplicate-connected groups), historical test18 fruit IDs unchanged. CAL040/041 grouped together by identical WAV SHA. Audit source hashes and fail if development/test share WAV data. Original44.1kHz workbook contains the same fruit cohort; it is recovered bandwidth, NOT additional independent fruit data.
- Reuse exactly the 3 outer fruit/hash-disjoint folds from reports/portable_training/folds.json. Within each outer train, choose stratified group-disjoint 20% inner validation seed73. Choose epochs using inner validation ONLY, then refit on all outer train at fixed epoch count. Outer folds score configuration selection; they are not unbiased outer nested estimates after selecting from them. No early stopping on outer fold.
- Clean fruit mean probabilities primary reporting, balanced accuracy, macroF1, class recall and confusion. Additional majority vote and ridge-balanced aggregation reported; choose aggregation via development only.
- Primary robustness rank: 0.7 clean fruit macroF1 + 0.3 fruit macroF1 under fixed 15dB real ESC50 background corruption. Stress metrics describe synthetic mixtures, not real target-microphone performance. Do not choose parameters from historical test.
- After configuration/epoch/aggregation/calibration locked, evaluate historical54 recordings/18 fruits once for this research round. Do not search more configurations from those results. If not improved retain baseline.

## Finite candidates

1. Frozen CLAP larger_clap_general audio embeddings, pinned HF revision ada0c23a36c4e8582805bb38fec3905903f18b41; zero-padding, no repeated-waveform artificial events. Regularized linear/RBF heads and MLP (128/64, dropout0.3, class/fruit balancing), fit from train-fold only. Benchmark/teacher Windows, never pretend CLAP fits ESP32.
2. Student frequency CNN on portable-v1 16kHz/40x20 input, all detected-event windows. Compare clean training with robust waveform augmentation (real environmental noise, time/gain/microphone EQ), and fixed regularization. Standard convolutions only; no integer quantization.
3. Bandwidth-preserving student: causal32kHz and mel64 spanning80..15000Hz; FFT1024, Hann800/hop320, 200ms windows. Evaluate the same detected event offsets and same fruit folds. Can use ESP32 but requires a NEW declared DSP contract; no silent change to old firmware.
4. Resonance-spectrum compact head (pooled log spectrum/mel, decay features), regularized linear/MLP/RBF model to test whether CNN is needed. Scalers/PCA fit only on train.
5. Distill only if CLAP is useful on development; teacher/student train sets kept inside respective fold, teacher soft targets never generated from held-out labels. Fixed loss blends 0.5/0.5 supervised/soft-target CE. Evaluate against identically trained non-distilled student.

Event segmentation protocol will be saved with its exact fixed parameters before any model score: all events from same WAV/fruit remain together; no manual relabeling based on predicted errors. All-event sessions are algorithmically segmented candidates, not confirmed 5–7 independent physical taps. Never duplicate a fixture to claim more taps.

## Additional data

Search public coconut maturity acoustic data with source/label/license/group evidence. Do not add images, chemistry datasets, incompatible ripeness labels or unlabeled YouTube knocks as maturity ground truth. No messages to authors without user instruction.

Acquire selected ESC50 environment noise, pinned upstream revision 33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6. Source recording groups/folds1–4 training-only background; fold5 stress-only background. This is extra NOISE data, not extra labeled coconuts. Save metadata, license and SHA256; raw WAV/model downloads stay out of Git.

## Gates and output

Require finite float32 tensors, no int8/uint8/int16 inference tensors, lossless packing roundtrip, PC numerical parity. Embedded latency/arena figures are measured on actual chip separately if a deployable candidate is selected. Calibration/rejection may reduce coverage; always report both coverage and errors, never advertise rejected fruits as correct.

Deliver updated Markdown report + models/source branch, copied to Windows Downloads, including unsuccessful experiments and limits. No target-microphone accuracy promise without target recordings.


## PHASE2.md

# Phase2, development only — no historical test opened

The first9 configurations show unstable rare-class discrimination and a substantial clean/noise gap in frozen CLAP and pooled spectrum. Before any historical test evaluation, add a finite event-segmentation sensitivity study inspired by MDPI2026/8/9/395: high-frequency energy-selected100ms frames (5..15kHz), 25ms frame hop, top10% per recording. These overlap and are NOT independent knocks or new fruit data. No fruit is removed based on predictions.

Use the same old development cohort, duplicate-connected outer folds and inner stopping. Compare CLAP linear, CLAP256/128/64 regularized focal MLP, and CNN32 robust on64x10 logmel. All event/noise sources still train vs stress-disjoint. Segmentation alternatives are selected on development only. Teacher100ms padding remains zero, no repeat. This is an inspired sensitivity study, not a reproduction claim of the published score.

After this finite addition, score top deployable candidates with seeds42/17/73 OOF ensemble at the already selected inner epochs, and select before historical test. Distill only when teacher development robustness is better than the corresponding student. Save this protocol addition and data manifest before scoring the new representations.


## PHASE3.md

# Fixed final resonance ablation — development only

No historical test has been opened in this research round. Phase1 ensembles are not consistently better, and CLAP's noise gap remains material. Test one physics-motivated high-resolution representation before closing selection: 4096-point power FFT of the16000Hz200ms event after removing the10ms pre-onset portion, Hann3040, sample256 frequency values (192 linear80..2000Hz,64 log2000..7900Hz), natural log+1e-10 then per-window spectral mean subtraction; append4 normalized quarter-window log energy ratios and crest factor.

Three fixed classifiers, same outer fruit/hash folds: regularized linear logistic(C1), class-balanced RBF prototype network(16 k-means centers/class; train-only standardization, gamma1/dimension, logisticC1), and the same prototype model with2 train-only real-noise/EQ augmented views. All hyperparameters fixed here; no inner validation needed for these closed-form fits. Exportable RBF centers are compact float32 weights; no int8. Class/fruit balancing remains train-only. Select together with prior candidates by the original0.7cleanF1+0.3stressF1 rule; no new search after historical test.


## SOURCES.md

# Nguồn đã kiểm tra12/12/2026

- Caladcad/Piedad: https://data.mendeley.com/datasets/hxh8kd3snj/1 ; CC BY4.0 theo trang nguồn; workbook hiện có SHA629fbc02a8ffac1a40222a2c6a536a1e4a51e812fe9defaaed93417e6c151971. Dữ liệu phân phối127 trái, dùng lại tại https://pmc.ncbi.nlm.nih.gov/articles/PMC9926183/ và nhiều paper sau. Đây không phải nhiều bộ trái độc lập.
- CLAP/multi-event2026: https://www.mdpi.com/2624-7402/8/9/395 . Frozen CLAP và gộp nhiều frame là giả thuyết nghiên cứu; paper dùng một cách chia khác và cùng nguồn trái. Chưa được suy ra kết quả hay khả năng chạy trên ESP32 của CoCo. Study100ms ở đây có khác hop/detector/normalization/holdout, không phải tái lập chính xác paper.
- CLAP official checkpoint: https://huggingface.co/laion/larger_clap_general ; revision ada0c23a36c4e8582805bb38fec3905903f18b41. API: https://huggingface.co/docs/transformers/model_doc/clap . Encoder đóng băng, chỉ fit downstream head trên train fold; không giả checkpoint là additional labeled coconut data.
- ESC50: https://github.com/karolpiczak/ESC-50 ; revision33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6. Upstream license CC BY-NC4.0; bản LICENSE lưu trong data/external/robust_noise. Tải320 file thuộc8 loại môi trường. Nguồn ghi âm gốc không giao giữa trainnoise(fold1–4) và developmentstress(fold5); hash/URL cụ thể tại noise_provenance.json. Stress là phép trộn tổng hợp, chưa phải mic thật.
- Tìm thêm trên Mendeley/Zenodo/Kaggle/GitHub: chưa xác minh được bộ âm thanh mới có nhãn3 lớp tương thích và fruit-group provenance đủ dùng. Các kết quả ảnh dừa/hoá học/roasted coconut hoặc nghiên cứu chỉ mô tả mà không cung cấp WAV/group-label không được đưa vào training. Dataset mmc345tfjw có nhãn2 lớp nhưng không xác minh được audio/group phù hợp nên không nhập. Không liên hệ/tự gửi tin cho tác giả.
- PyTorch pinned2.9.1 CUDA12.8 install theo https://pytorch.org/get-started/previous-versions/ ; Torch env tách riêng TensorFlow, không sửa môi trường baseline.


## MANUAL_COLLECTION.md

# Thu dữ liệu đích — gõ bằng tay

Người dùng xác nhận12/12/2026: gõ bằng tay; có micro nhưng chưa gắn. Chưa biết mã micro và chânI2S, không tự chọn pin hay khởi tạo capture giả.

1. Mỗi trái có fruit_id duy nhất suốt mọi phiên/ngày/micro. Ghi giống/vỏ còn hay đã bóc, micro_model, ngày/phiên, người gõ, dụng cụ, khoảng cách/vị trí micro và vị trí gõ. Ghi5–7 lần gõ riêng, cách nhau đủ để tiếng trước suy giảm; giữ0,5s nền trước/sau. Ưu tiên lưu raw PCM32/48kHz (giữ băng đến15kHz); nếu chỉ có16kHz phải đánh dấu bandwidth_limited, không giả là nguồn toàn băng.
2. Lưu WAV nguyên gốc, chưa peak-normalize/chưa cắt/chưa lọc. Ghi số tiếng gõ thực đã kiểm; không lấy số peak tự phát hiện thay xác nhận của người thu.
3. Nhãn maturity cần người có kinh nghiệm xác nhận và/hoặc ghi nhận sau mở trái. Ghi tiêu chí gán non/vừa/già; không dùng tuổi/nước/cơm mặc định và không ghi nhãn dự đoán vào ground truth. Không chắc thì label=unknown, giữ để đánh giá capture nhưng loại khỏi supervised training.
4. Ưu tiên thêm trái non và vừa; nhiều trái độc lập quan trọng hơn gõ lặp hàng trăm lần cùng trái. Sau protocol mẫu đầu, thu thêm nhiều ngày/người/vị trí/độ mạnh và điều kiện nền.
5. Khóa fruit_id theo development/calibration/confirmation từ đầu; mọi gõ/phiên/cửa sổ của cùng trái luôn cùng split. Ưu tiên một confirmation từ đợt thu khác, không dùng để dò model. Kiểm hash trùng và liên kết WAV nguồn trước train.
6. Log clipping, tín hiệu yếu, không thấy onset, gõ kép, tiếng nói/va chạm, hàng đợi tràn. Nếu7 gõ không đồng thuận hoặc tín hiệu lỗi thì yêu cầu đo lại, không ép nhãn. Chỉ báo độ chính xác khi có đủ ground truth và luôn báo coverage/tỷ lệ từ chối.

CSV gợi ý (để trống nếu chưa biết, không tự điền giá trị minh họa):

```csv
fruit_id,session_id,recording_path,true_label,label_source,label_verified_by,tap_count_confirmed,tapper_id,tap_tool,mic_model,sample_rate,variety,husk_state,mic_distance_cm,environment,date,split,notes
```

Model dự đoán lưu trong bảng riêng với model_hash, predicted_label, probabilities, quality_flags; không bao giờ ghi đè true_label. Chưa thu được bản ghi thực từ micro ESP32 trong lượt nghiên cứu này.


## Frozen model manifest

```json
{
  "frontend_id": "robust-highband-frame-v2",
  "candidate": "paper_cnn32_robust_ensemble",
  "class_names": [
    "premature",
    "mature",
    "overmature"
  ],
  "sample_rate": 32000,
  "window_samples": 3200,
  "feature_shape": [
    64,
    10,
    1
  ],
  "n_mels": 64,
  "n_fft": 1024,
  "win_length": 800,
  "hop_length": 320,
  "fmin": 80,
  "fmax": 15000,
  "log_eps": 1e-06,
  "precision": "float32",
  "models": {
    "model_float32.tflite": "bf0aadc4efa6ff1d9eb72d292c629237e4e8ba63399bbd04fdb1f7b44194e743",
    "cnn_model.keras": "ad8c30a1cfc445663e0d3d46ad01c546c8b677b24e562ca25b0c0ad0612a4de6"
  },
  "model_bytes": 152208,
  "lossless_bytes": 130855,
  "parameters": 34713,
  "seeds": [
    42,
    17,
    73
  ],
  "epochs": 14,
  "aggregation": "ridge_mean",
  "temperature": 0.5629932742623275,
  "empirical_oof_rejection_policy": {
    "threshold": 0.8,
    "accepted": 63,
    "total": 109,
    "coverage": 0.5779816513761468,
    "errors": 5,
    "error_rate": 0.07936507936507936,
    "accepted_true_class_counts": [
      2,
      11,
      50
    ]
  },
  "calibration_scope": "selected development OOF only, not target-microphone calibrated",
  "keras_vs_tflite_max_error": 3.2782554626464844e-07,
  "operators": [
    "MUL",
    "ADD",
    "CONV_2D",
    "MAX_POOL_2D",
    "CONV_2D",
    "MAX_POOL_2D",
    "CONV_2D",
    "MAX_POOL_2D",
    "AVERAGE_POOL_2D",
    "SHAPE",
    "STRIDED_SLICE",
    "PACK",
    "RESHAPE",
    "FULLY_CONNECTED",
    "SOFTMAX",
    "MUL",
    "ADD",
    "CONV_2D",
    "MAX_POOL_2D",
    "CONV_2D",
    "MAX_POOL_2D",
    "CONV_2D",
    "MAX_POOL_2D",
    "AVERAGE_POOL_2D",
    "SHAPE",
    "STRIDED_SLICE",
    "PACK",
    "RESHAPE",
    "FULLY_CONNECTED",
    "SOFTMAX",
    "ADD",
    "MUL",
    "ADD",
    "CONV_2D",
    "MAX_POOL_2D",
    "CONV_2D",
    "MAX_POOL_2D",
    "CONV_2D",
    "MAX_POOL_2D",
    "AVERAGE_POOL_2D",
    "SHAPE",
    "STRIDED_SLICE",
    "PACK",
    "RESHAPE",
    "FULLY_CONNECTED",
    "SOFTMAX",
    "ADD",
    "MUL"
  ],
  "deployment_status": "research_candidate_not_field_validated",
  "historical_test_not_opened_at_export": true,
  "promotion_status": "not_promoted_baseline_retained",
  "evaluation_report": "../../../reports/robust_research/historical_test_evaluation.json"
}

```
