"""Causal multi-event v3 reference, designed for exact float32 PC/chip replay."""
from __future__ import annotations
import numpy as np
from scipy.signal import find_peaks,sosfilt
from coco.portable_frontend import SOS,energy_rms
from coco.preprocessing import extract_tap_window,normalize_amplitude
from coco.config import FeatureConfig
from coco.features import extract_log_mel

def windows_from_pcm16(pcm:np.ndarray):
    x=np.asarray(pcm)
    if x.dtype!=np.int16 or x.ndim!=1 or not 80<=len(x)<=48000:raise ValueError('Expected80..48000 monoPCM16 samples at16kHz')
    z=sosfilt(SOS,x.astype(np.float32)/np.float32(32768)).astype(np.float32)
    rms=energy_rms(z)
    if float(rms.max())<=1e-8 or not np.any(z):raise ValueError('No signal')
    peaks,_=find_peaks(rms,height=np.float32(.25)*rms.max(),prominence=np.float32(.18)*rms.max(),distance=320)
    if len(peaks)==0:peaks=np.array([int(rms.argmax())])
    if len(peaks)>4:peaks=np.sort(peaks[np.argsort(rms[peaks])[-4:]])
    windows=[];onsets=[]
    for p in peaks:
        q=int(p);threshold=max(np.float32(1e-7),np.float32(.15)*rms[p]);limit=max(0,int(p)-40)
        while q>limit and rms[q-1]>=threshold:q-=1
        onset=q*16;w=normalize_amplitude(extract_tap_window(z,onset_sample=onset))
        if np.any(w):windows.append(w);onsets.append(onset)
    if not windows:raise ValueError('No valid event window')
    return np.array(windows,np.float32),np.array(onsets,np.int32)

def logmel(wave,fmax=8000.):
    return extract_log_mel(np.asarray(wave,np.float32),cfg=FeatureConfig(fmax=fmax))
