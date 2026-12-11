"""Portable front-end v1 reference, matching firmware/esp32s3_full/frontend.h.

This is an explicitly different front-end from the trained zero-phase/hybrid
baseline. No model training or threshold selection is performed here.
"""
from __future__ import annotations
import numpy as np
from scipy.signal import butter,sosfilt
from coco.preprocessing import extract_tap_window,normalize_amplitude
from coco.features import extract_log_mel
from coco.config import FeatureConfig

SAMPLE_RATE=16000
SOS=butter(4,80/(SAMPLE_RATE/2),btype='highpass',output='sos').astype(np.float32)

def energy_rms(signal:np.ndarray)->np.ndarray:
    """80-sample RMS / 16-sample hop, sequential float32 accumulation."""
    x=np.asarray(signal,dtype=np.float32)
    if x.ndim!=1 or not 80<=len(x)<=48000:
        raise ValueError('Expected a mono clip of 80..48000 samples')
    count=1+(len(x)-80)//16
    sums=np.zeros(count,np.float32)
    for j in range(80):
        v=x[j:j+count*16:16]
        sums+=v*v
    return np.sqrt(sums/np.float32(80)+np.float32(1e-12)).astype(np.float32)

def portable_window(signal:np.ndarray)->tuple[np.ndarray,int]:
    """Causal zero-state SOS per clip -> energy onset -> 3200 samples -> peak norm."""
    x=np.asarray(signal,dtype=np.float32)
    if x.ndim!=1 or not 80<=len(x)<=48000 or not np.isfinite(x).all():
        raise ValueError('Expected finite mono float32 PCM, 80..48000 samples')
    filtered=sosfilt(SOS,x).astype(np.float32)
    rms=energy_rms(filtered);peak=float(rms.max())
    target=int(np.flatnonzero(rms>=np.float32(.4)*rms.max())[0]) if peak>1e-8 else 0
    threshold=max(np.float32(1e-7),np.float32(.15)*rms.max())
    while target>0 and rms[target-1]>=threshold:
        target-=1
    onset=target*16
    window=normalize_amplitude(extract_tap_window(filtered,onset_sample=onset))
    return window,onset

def features_from_pcm16(pcm:np.ndarray)->tuple[np.ndarray,int]:
    """PCM int16 transport; all DSP/feature computation is float32.

    The C++ caller rejects a silent/invalid normalized window instead of
    invoking the model. Raise here for the same unsupported/no-signal case.
    """
    x=np.asarray(pcm)
    if x.dtype!=np.int16:
        raise ValueError('Expected int16 PCM source data, not quantized model inputs')
    window,onset=portable_window(x.astype(np.float32)/np.float32(32768))
    if not np.any(window):
        raise ValueError('No signal in the extracted window')
    return extract_log_mel(window,cfg=FeatureConfig()),onset
