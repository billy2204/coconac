# Locked robustness candidate — research only

Model SHA256 bf0aadc4efa6ff1d9eb72d292c629237e4e8ba63399bbd04fdb1f7b44194e743. Float32 152208bytes, losslesszlib 130855bytes. Input64x10 logmel from32kHz100ms windows;3CNN ensemble. Keep model_manifest.json beside model.

Historical test14/18fruit (same as original baseline), macroF10.4933 (baseline0.6822). Mature3/5, premature0/1. Not promoted; original board firmware restored after hardware checks. See reports/robust_research/REPORT.md.

Use scripts/predict_robust.py with native>=32kHz WAVs ofONE fruit. Generic scripts/predict.py uses a different frontend and must not be used with this model. Never upsample16kHz to pretend original highband is recovered. Policy output is experimental, not target-microphone calibrated.

hardware_features.npz contains54 feature/probability references, not raw audio. DSP tables/firmware in firmware/esp32s3_robust. RawPCM fixture and test binary remain outsideGit. cnn_model.keras in deliveryZIP is the complete ensemble and is not committed. No microphone input was recorded.
