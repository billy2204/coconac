# Portable float32 training candidate — 12/12/2026

Research candidate only. Not promoted: primary fruit test accuracy 12/18, versus the old model 13/18 on the same portable-v1 frontend. See reports/portable_training/REPORT.md.

Model: ensemble of three frequency-preserving CNNs, seeds 42/17/73; 19,617 parameters. TFLite 91,196 bytes; zlib 74,907 bytes; all inference float32. int32 tensors are shape/index constants. No int8/uint8/int16 inference tensors. PCM16 is audio transport only.

Keep model_manifest.json and config.yaml beside the model. The manifest selects the causal portable-v1 frontend and verifies model SHA-256. The audio section in config.yaml is inherited for legacy compatibility; its hybrid setting is NOT used for this manifest. Do not run the new model through legacy preprocessing.py or through old features from the original model.

Input WAV: mono PCM16, 16 kHz, 80..48,000 samples; silent windows are rejected. The prediction command takes only the first detected event per recording; it does not implement a calibrated 5–7 tap session.

```bash
.venv/bin/python scripts/predict.py data/raw/CAL-001/1_condenser.wav --model artifacts/portable_training/model_float32.tflite
```

verification_vectors.npz contains 54 first-event portable inputs with reference probabilities and true fruit labels. zlib.decompress(model_float32.tflite.zlib) must exactly equal model_float32.tflite.

The optional cnn_model.keras in the Windows delivery ZIP is the complete float32 ensemble. It is kept out of Git along with member checkpoints. ESP32 firmware/weights remain at the previously verified baseline. New model latency and arena use have NOT been measured on ESP32.
