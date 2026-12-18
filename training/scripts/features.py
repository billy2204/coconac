"""ESP32-S3 reference features for a 200 ms, 16 kHz tap window."""

import numpy as np
from scipy.signal import butter

SOS = butter(4, 80 / 8000, btype="highpass", output="sos").astype(np.float32)


def logmel(wave):
    import librosa

    samples = np.asarray(wave, dtype=np.float32)
    if samples.shape != (3200,) or not np.isfinite(samples).all():
        raise ValueError("Expected 3200 finite samples")
    mel = librosa.feature.melspectrogram(
        y=samples,
        sr=16000,
        n_fft=512,
        win_length=400,
        hop_length=160,
        n_mels=40,
        fmin=80.0,
        fmax=8000.0,
        power=2.0,
        center=True,
    )
    return np.log(np.maximum(mel, 0.0) + 1e-6).astype(np.float32)[:, :20]
