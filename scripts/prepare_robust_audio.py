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
