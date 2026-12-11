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
