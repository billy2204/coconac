"""Corrected development-only validation of recovered architectures; float32 only."""
from __future__ import annotations
import os,json,time,hashlib,gc
from pathlib import Path
import numpy as np,pandas as pd,soundfile as sf
import tensorflow as tf
from sklearn.model_selection import train_test_split
from coco.config import PipelineConfig,AugmentationConfig
from coco.datasets import discover_dataset,group_stratified_split
from coco.resume_frontend import windows_from_pcm16,logmel
from coco.models.antigravity import build_spatial_cnn,build_spatial_dscnn_s3,build_hybrid_spatial_s3
from coco.augmentation import augment_waveform
from coco.preprocessing import normalize_amplitude
from research_robust_models import Stop,metric,weights
from prepare_robust_audio import noise_bank,mix_noise
R=Path('reports/antigravity_resume');C=Path('/home/billy/CoCo-training-cache/antigravity-resume-20261213');C.mkdir(exist_ok=True)
CONFIGS=[{'name':'Spatial8k','kind':'spatial','fmax':8000.},{'name':'Spatial5k5','kind':'spatial','fmax':5500.},{'name':'Hybrid8k','kind':'hybrid','fmax':8000.},{'name':'Hybrid5k5','kind':'hybrid','fmax':5500.},{'name':'DS8k','kind':'ds','fmax':8000.}]
BUILDERS={'spatial':build_spatial_cnn,'hybrid':build_hybrid_spatial_s3,'ds':build_spatial_dscnn_s3}
def write(name,x):(R/name).write_text(json.dumps(x,indent=2,default=str)+'\n')
def prepare(frame,split):
    W=[];Y=[];F=[];RID=[];manifest=[]
    for r in frame.itertuples():
        pcm,sr=sf.read(r.filepath,dtype='int16');assert sr==16000
        windows,onsets=windows_from_pcm16(pcm)
        for w,onset in zip(windows,onsets):
            W.append(w);Y.append(int(r.label));F.append(str(r.coconut_id));RID.append(Path(r.filepath).name);manifest.append({'fruit':str(r.coconut_id),'label':int(r.label),'source':str(r.filepath),'source_sha256':hashlib.sha256(Path(r.filepath).read_bytes()).hexdigest(),'onset':int(onset)})
    a={'waves':np.array(W,np.float32),'labels':np.array(Y),'fruits':np.array(F),'ridges':np.array(RID)}
    np.savez_compressed(C/f'{split}_events.npz',**a);write(f'{split}_events.json',manifest);return a

def make_train(a,ix,conf,seed):
    rng=np.random.default_rng(seed);w=a['waves'][ix];y=a['labels'][ix];f=a['fruits'][ix];xx=[];yy=[];ff=[]
    counts=np.bincount(y,minlength=3);target=counts.max()*4;augcfg=AugmentationConfig(time_shift_ms=10,snr_db_min=18,snr_db_max=32,gain_db_range=3,esc50_prob=.5)
    bank=noise_bank('training_noise',16000)
    for waveform,label,fruit in zip(w,y,f):
        copies=max(3,min(10,int(round((target-counts[label])/counts[label]))))
        for j in range(copies+1):
            z=waveform if j==0 else normalize_amplitude(augment_waveform(waveform,augcfg,noise_bank=bank,rng=rng))
            m=logmel(z,conf['fmax'])
            if j>0 and rng.random()<.55:
                m=m.copy();fill=float(m.min());fw=int(rng.integers(0,5));tw=int(rng.integers(0,3))
                if fw:at=int(rng.integers(0,41-fw));m[at:at+fw]=fill
                if tw:at=int(rng.integers(0,21-tw));m[:,at:at+tw]=fill
            xx.append(m[...,None]);yy.append(label);ff.append(fruit)
    x=np.array(xx,np.float32);y=np.array(yy);f=np.array(ff);return x,y,weights(y,f)

def build(conf,mean,std):
    core=BUILDERS[conf['kind']]();inp=tf.keras.Input(shape=(40,20,1));z=tf.keras.layers.Rescaling(1/std,offset=-mean/std)(inp);out=core(z,training=False) if False else core(z)
    model=tf.keras.Model(inp,out,name='resume_'+conf['name']);model.compile(optimizer=tf.keras.optimizers.Adam(.001),loss='sparse_categorical_crossentropy');return model

def fit(a,x,ix,conf,seed,epochs=None,val=None):
    tf.keras.backend.clear_session();tf.keras.utils.set_random_seed(seed);xx,y,sw=make_train(a,ix,conf,seed+100);m=build(conf,float(xx.mean()),max(float(xx.std()),1e-6));cb=[];stop=None
    if epochs is None:
        stop=Stop(x[val],a['labels'][val],a['fruits'][val],a['ridges'][val],patience=15);cb=[stop]
    m.fit(xx,y,sample_weight=sw,batch_size=32,epochs=epochs or 80,callbacks=cb,verbose=0);return m,epochs or stop.epoch,[] if stop is None else stop.history

def main():
    gpu=tf.config.list_physical_devices('GPU');assert gpu
    for g in gpu:tf.config.experimental.set_memory_growth(g,True)
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
    cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml');tr,va,te=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split);dev=pd.concat([tr,va],ignore_index=True)
    dh={hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in dev.filepath};th={hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in te.filepath};assert not dh&th
    a=prepare(dev,'development');N=len(a['labels']);folds=json.loads(Path('reports/portable_training/folds.json').read_text());groups=np.array(['CAL-040' if f=='CAL-041' else f for f in a['fruits']]);splits=[]
    for row in folds:
        outer=np.isin(a['fruits'],row['train']);ov=np.flatnonzero(np.isin(a['fruits'],row['validation']));ids=np.unique(groups[outer]);y=np.array([a['labels'][np.flatnonzero(groups==f)[0]] for f in ids]);ti,vi=train_test_split(ids,test_size=.2,stratify=y,random_state=73+row['fold']);it=np.flatnonzero(outer&np.isin(groups,ti));iv=np.flatnonzero(outer&np.isin(groups,vi));oi=np.flatnonzero(outer)
        assert not set(groups[it])&set(groups[iv]) and not set(groups[oi])&set(groups[ov]);splits.append((row['fold'],it,iv,oi,ov))
        def hs(ix):return {hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in dev[dev.coconut_id.isin(set(a['fruits'][ix]))].filepath}
        assert not hs(it)&hs(iv) and not hs(oi)&hs(ov)
    write('folds.json',[{'fold':k,'train':sorted(set(a['fruits'][ti])),'inner_validation':sorted(set(a['fruits'][vi])),'outer_train':sorted(set(a['fruits'][oi])),'outer_validation':sorted(set(a['fruits'][ov]))} for k,ti,vi,oi,ov in splits]);write('candidate_grid.json',CONFIGS)
    noise=noise_bank('stress_only',16000);rng=np.random.default_rng(20261213);nw=np.array([mix_noise(w,noise[int(rng.integers(len(noise)))],15,rng) for w in a['waves']]);np.save(C/'development_noise_waves.npy',nw)
    results=[]
    for conf in CONFIGS:
        x=np.stack([logmel(w,conf['fmax']) for w in a['waves']])[...,None];xn=np.stack([logmel(w,conf['fmax']) for w in nw])[...,None]
        for k,ti,vi,oi,ov in splits:
            dest=R/f"{conf['name']}_fold{k}.json"
            if dest.exists():results.append(json.loads(dest.read_text()));continue
            start=time.time();print('INNER',conf['name'],k,len(ti),len(vi),flush=True);m,epoch,h=fit(a,x,ti,conf,42,val=vi);write(f"{conf['name']}_fold{k}_history.json",h);del m;gc.collect()
            print('REFIT',conf['name'],k,epoch,flush=True);m,_,_=fit(a,x,oi,conf,42,epochs=epoch);p=m.predict(x[ov],verbose=0);pn=m.predict(xn[ov],verbose=0);clean=metric(a['labels'][ov],a['fruits'][ov],a['ridges'][ov],p);noisy=metric(a['labels'][ov],a['fruits'][ov],a['ridges'][ov],pn)
            rec={'candidate':conf,'fold':k,'epochs':epoch,'clean':clean,'noise15db':noisy,'score':.7*clean['macro_f1']+.3*noisy['macro_f1'],'seconds':time.time()-start};write(dest.name,rec);np.savez_compressed(dest.with_suffix('.npz'),indices=ov,probabilities=p,noisy_probabilities=pn,fruits=a['fruits'][ov],ridges=a['ridges'][ov],labels=a['labels'][ov]);m.save(C/f"{conf['name']}_fold{k}.keras");results.append(rec);write('cv_results.json',results);print('CV_RESULT',json.dumps(rec),flush=True);del m;gc.collect()
    rank=[]
    for conf in CONFIGS:
        rr=[r for r in results if r['candidate']['name']==conf['name']];rank.append({'candidate':conf,'mean_score':float(np.mean([r['score'] for r in rr])),'mean_clean_f1':float(np.mean([r['clean']['macro_f1'] for r in rr])),'mean_noise_f1':float(np.mean([r['noise15db']['macro_f1'] for r in rr])),'refit_epochs':int(np.median([r['epochs'] for r in rr]))})
    rank.sort(key=lambda r:-r['mean_score']);write('selection_locked.json',{'selected':rank[0],'ranking':rank,'historical_test_opened_this_round':False,'precision':'float32','seed':42,'promotion_gate':'fruit_accuracy>=14/18 and macroF1>=0.6822 plus hardware numeric parity'});print('SELECTION_LOCKED',json.dumps(rank[0]),flush=True)
if __name__=='__main__':main()
