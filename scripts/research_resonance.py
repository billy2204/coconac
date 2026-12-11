"""High-resolution resonance-spectrum classifiers; all fits are train-fold only."""
from pathlib import Path
import json,os
import numpy as np
from scipy.signal import resample_poly
from scipy.special import softmax
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.cluster import KMeans
from research_robust_models import read_data,splits,weights,metric,write,REP,CACHE
from prepare_robust_audio import noise_bank,mix_noise,norm
FREQ=np.r_[np.linspace(80,2000,192,endpoint=False),np.geomspace(2000,7900,64)].astype(np.float32)

def resonance(w):
    z=np.asarray(w,np.float32)[160:];win=np.hanning(len(z)).astype(np.float32)
    f=np.fft.rfft(z*win,n=4096);power=(f.real*f.real+f.imag*f.imag)/np.sum(win*win)
    v=np.log(np.interp(FREQ,np.fft.rfftfreq(4096,1/16000),power)+1e-10).astype(np.float32);v-=v.mean()
    chunks=np.array_split(w,4);en=np.array([np.mean(c*c)+1e-10 for c in chunks]);en=np.log(en/en.sum()).astype(np.float32)
    crest=np.array([np.log(np.max(np.abs(w))/(np.sqrt(np.mean(w*w))+1e-8)+1e-8)],np.float32)
    return np.r_[v,en,crest].astype(np.float32)

def train_model(x,y,f,proto):
    sw=weights(y,f);sc=StandardScaler().fit(x);z=sc.transform(x).astype(np.float32);gamma=1/z.shape[1]
    centers=None
    if proto:
        centers=np.concatenate([KMeans(n_clusters=min(16,int((y==c).sum())),n_init=10,random_state=42).fit(z[y==c],sample_weight=sw[y==c]).cluster_centers_ for c in range(3)])
        z=np.exp(-gamma*np.maximum(((z[:,None,:]-centers[None,:,:])**2).sum(2),0)).astype(np.float32)
    model=LogisticRegression(C=1.,max_iter=1500).fit(z,y,sample_weight=sw)
    return sc,centers,gamma,model

def run_predict(model,x):
    sc,c,g,m=model;z=sc.transform(x).astype(np.float32)
    if c is not None:z=np.exp(-g*np.maximum(((z[:,None,:]-c[None,:,:])**2).sum(2),0)).astype(np.float32)
    return m.predict_proba(z).astype(np.float32)

def save_model(model,path):
    sc,c,g,m=model
    np.savez_compressed(path,mean=sc.mean_.astype(np.float32),scale=sc.scale_.astype(np.float32),centers=np.empty((0,len(sc.mean_)),np.float32) if c is None else c.astype(np.float32),gamma=np.float32(g),coef=m.coef_.astype(np.float32),intercept=m.intercept_.astype(np.float32))

def make_training(data,ix,robust,seed):
    w=data['waves16'][ix];y=data['labels'][ix];f=data['fruits'][ix];x=[np.stack([resonance(a) for a in w])]
    if robust:
        ns=noise_bank('training_noise',16000);rng=np.random.default_rng(seed)
        for _ in range(2):
            out=[]
            for a in w:
                z=mix_noise(a,ns[int(rng.integers(len(ns)))],float(rng.uniform(15,35)),rng)
                hz=np.fft.rfft(z);db=np.interp(np.linspace(0,1,len(hz)),np.linspace(0,1,8),rng.uniform(-4,4,8));z=norm(np.fft.irfft(hz*10**(db/20),n=len(z)))
                out.append(resonance(z))
            x.append(np.stack(out))
    return np.concatenate(x),np.tile(y,len(x)),np.tile(f,len(x))

def main():
    data=read_data();a=np.load(CACHE/'development_events.npz');wave_noise=np.array([resample_poly(x,1,3).astype(np.float32) for x in a['noisy48']]);clean=np.stack([resonance(x) for x in data['waves16']]);noise=np.stack([resonance(x) for x in wave_noise])
    np.save(CACHE/'development_resonance.npy',clean);np.save(CACHE/'development_resonance_noise.npy',noise)
    configs=[{'name':'resonance_linear','proto':False,'robust':False},{'name':'resonance_rbf_centers','proto':True,'robust':False},{'name':'resonance_robust_rbf_centers','proto':True,'robust':True}]
    write('resonance_candidate_grid.json',configs);results=[]
    for conf in configs:
        for fold,ti,vi,oi,ov in splits(data):
            print('RESONANCE_TRAIN',conf['name'],fold,flush=True)
            x,y,f=make_training(data,oi,conf['robust'],42+fold);model=train_model(x,y,f,conf['proto'])
            p=run_predict(model,clean[ov]);n=run_predict(model,noise[ov]);cm=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);nm=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],n)
            rec={'candidate':conf['name'],'fold':fold,'epochs':1,'clean':cm,'noise15db':nm,'robust_score':.7*cm['macro_f1']+.3*nm['macro_f1']}
            save_model(model,CACHE/'models'/f"{conf['name']}_fold{fold}_weights.npz")
            np.savez_compressed(REP/f"{conf['name']}_fold{fold}.npz",indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=n)
            write(f"{conf['name']}_fold{fold}.json",rec);results.append(rec);write('resonance_results.json',results);print('RESONANCE_RESULT',json.dumps(rec),flush=True)
    print('RESONANCE_STUDY_DONE',flush=True)
if __name__=='__main__':main()
