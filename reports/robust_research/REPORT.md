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
