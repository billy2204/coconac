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
