"""Inner-stopped, grouped outer development comparison; NEVER evaluates old test."""
from __future__ import annotations
import os,json,time,gc,sys
from pathlib import Path
import numpy as np,pandas as pd
import tensorflow as tf
from scipy.special import softmax
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.metrics import f1_score,balanced_accuracy_score,confusion_matrix
from coco.models.cnn import build_small_cnn
from prepare_robust_audio import CACHE,REP,feature,noise_bank,mix_noise,norm

OUT=Path('artifacts/robust_research');SCRATCH=CACHE/'models';SCRATCH.mkdir(exist_ok=True)
CONFIGS=[
 {'name':'clap_linear','repr':'clap','model':'linear','C':1.0},
 {'name':'clap_rbf','repr':'clap','model':'rbf','C':3.0},
 {'name':'clap_mlp','repr':'clap','model':'mlp','hidden':[128,64]},
 {'name':'spectrum_linear','repr':'spectrum','model':'linear','C':1.0},
 {'name':'spectrum_rbf','repr':'spectrum','model':'rbf','C':3.0},
 {'name':'spectrum_mlp','repr':'spectrum','model':'mlp','hidden':[64,32]},
 {'name':'cnn16_clean','repr':'mel16','model':'cnn','robust':False,'channels':[8,16,32]},
 {'name':'cnn16_robust','repr':'mel16','model':'cnn','robust':True,'channels':[8,16,32]},
 {'name':'cnn32_robust','repr':'mel32','model':'cnn','robust':True,'channels':[16,24,32]},
]

def write(name,x):(REP/name).write_text(json.dumps(x,indent=2,default=str)+'\n')
def fruit_probs(f,r,p):
    ids=np.unique(f);out=[]
    for key in ids:
        ix=f==key
        out.append(np.mean([p[ix&(r==rid)].mean(0) for rid in np.unique(r[ix])],0))
    return ids,np.array(out)
def metric(y,f,r,p):
    ids,fp=fruit_probs(f,r,p);truth=np.array([y[np.flatnonzero(f==key)[0]] for key in ids]);pred=fp.argmax(1)
    return {'fruits':len(ids),'accuracy':float((pred==truth).mean()),'balanced_accuracy':float(balanced_accuracy_score(truth,pred)),'macro_f1':float(f1_score(truth,pred,labels=[0,1,2],average='macro',zero_division=0)),'confusion_matrix':confusion_matrix(truth,pred,labels=[0,1,2]).tolist(),'cross_entropy':float(-np.log(np.clip(fp[np.arange(len(truth)),truth],1e-7,1)).mean())}
def weights(y,f):
    ids=np.unique(f);n={c:sum(y[np.flatnonzero(f==key)[0]]==c for key in ids) for c in range(3)}
    w=np.array([1/(sum(f==key)*n[int(label)]) for key,label in zip(f,y)],np.float32)
    return w*len(w)/w.sum()
def spectrum(x):
    m=x[...,0];mean=m.mean(2);std=m.std(2);parts=np.array_split(np.arange(m.shape[1]),3)
    decay=np.stack([m[:,p,:5].mean((1,2))-m[:,p,-5:].mean((1,2)) for p in parts],1)
    return np.concatenate([mean,std,decay],1).astype(np.float32)

def read_data(split='development'):
    a=np.load(CACHE/f'{split}_events.npz');data={k:a[k] for k in ['labels','fruits','ridges','waves16','waves32']}
    for rep in ['mel16','mel32']:
        data[rep]=np.load(CACHE/f'{split}_{rep}.npy');data[rep+'_noise']=np.load(CACHE/f'{split}_noise{rep[-2:]}.npy')
    data['spectrum']=spectrum(data['mel32']);data['spectrum_noise']=spectrum(data['mel32_noise'])
    if (CACHE/f'{split}_clap_clean.npy').exists():
        data['clap']=np.load(CACHE/f'{split}_clap_clean.npy');data['clap_noise']=np.load(CACHE/f'{split}_clap_noise.npy')
    return data

class Stop(tf.keras.callbacks.Callback):
    def __init__(self,x,y,f,r,patience=16):
        super().__init__();self.x=x;self.y=y;self.f=f;self.r=r;self.patience=patience;self.best=-1;self.ce=1e9;self.epoch=0;self.wait=0;self.best_weights=None;self.history=[]
    def on_epoch_end(self,epoch,logs=None):
        p=self.model.predict(self.x,verbose=0);m=metric(self.y,self.f,self.r,p);self.history.append({'epoch':epoch+1,**m})
        if m['macro_f1']>self.best+1e-7 or (abs(m['macro_f1']-self.best)<1e-7 and m['cross_entropy']<self.ce):
            self.best=m['macro_f1'];self.ce=m['cross_entropy'];self.epoch=epoch+1;self.wait=0;self.best_weights=self.model.get_weights()
        else:self.wait+=1
        if self.wait>=self.patience:self.model.stop_training=True
    def on_train_end(self,logs=None):
        if self.best_weights is not None:self.model.set_weights(self.best_weights)

def augment(data,ix,conf,seed):
    base=data[conf['repr']][ix];y=data['labels'][ix];f=data['fruits'][ix]
    if conf['model']!='cnn':return base,y,f,None
    sr=16000 if conf['repr']=='mel16' else 32000
    waves=data['waves16' if sr==16000 else 'waves32'][ix];rng=np.random.default_rng(seed)
    noises=noise_bank('training_noise',sr) if conf.get('robust') else []
    xx=[base]
    for copy in range(2):
        ww=[]
        for w in waves:
            shift=int(rng.integers(-sr//100,sr//100+1));z=np.roll(w,shift).copy()
            if shift>0:z[:shift]=0
            elif shift<0:z[shift:]=0
            if conf.get('robust'):
                n=noises[int(rng.integers(len(noises)))];z=mix_noise(z,n,float(rng.uniform(15,35)),rng)
                # Smooth EQ simulates microphone response without pitch shifting resonances.
                hz=np.fft.rfft(z);db=np.interp(np.linspace(0,1,len(hz)),np.linspace(0,1,8),rng.uniform(-4,4,8))
                z=np.fft.irfft(hz*10**(db/20),n=len(z)).astype(np.float32)
                z=np.clip(z*10**(float(rng.uniform(-6,6))/20),-1,1)
            else:
                noise=rng.normal(size=len(z)).astype(np.float32);z=mix_noise(z,noise,float(rng.uniform(30,45)),rng)
            ww.append(norm(z))
        xx.append(np.stack([feature(w,sr) for w in ww])[...,None])
    return np.concatenate(xx),np.tile(y,3),np.tile(f,3),len(base)

def new_model(shape,conf,mean,std):
    if conf['model']=='cnn':
        m=build_small_cnn(input_shape=shape,channels=tuple(conf['channels']),head='frequency',dropout_rate=.3,learning_rate=.0007,input_mean=float(mean),input_std=float(std))
    else:
        inp=tf.keras.Input(shape=shape);z=tf.keras.layers.Normalization(mean=mean,variance=std**2)(inp)
        for layer_index,width in enumerate(conf['hidden']):
            z=tf.keras.layers.Dense(width,activation=None if conf.get('batchnorm') else 'relu',kernel_regularizer=tf.keras.regularizers.L2(.001))(z)
            if conf.get('batchnorm'):
                z=tf.keras.layers.BatchNormalization()(z);z=tf.keras.layers.ReLU()(z)
            z=tf.keras.layers.Dropout(conf.get('dropouts',[.3]*len(conf['hidden']))[layer_index])(z)
        m=tf.keras.Model(inp,tf.keras.layers.Dense(3,activation='softmax')(z))
    loss=tf.keras.losses.CategoricalCrossentropy(label_smoothing=.03)
    if conf.get('focal'):
        def loss(y,p):
            p=tf.clip_by_value(p,1e-7,1-1e-7);y=.95*y+.05/3
            return -tf.reduce_sum(y*(1-p)**2*tf.math.log(p),axis=1)
    opt=tf.keras.optimizers.AdamW(.0003,weight_decay=.001) if conf.get('batchnorm') else tf.keras.optimizers.Adam(.0007 if conf['model']=='cnn' else .0003)
    m.compile(optimizer=opt,loss=loss)
    return m

def fit(data,trainix,valix,conf,seed,epochs=None,soft_targets=None):
    tf.keras.backend.clear_session();tf.keras.utils.set_random_seed(seed)
    x,y,f,nbase=augment(data,trainix,conf,seed+111);w=weights(y,f)
    if conf['model'] in ['linear','rbf']:
        sc=StandardScaler().fit(x);z=sc.transform(x)
        if conf['model']=='linear':m=LogisticRegression(C=conf['C'],max_iter=1500,solver='lbfgs')
        else:m=SVC(C=conf['C'],gamma='scale',decision_function_shape='ovr')
        m.fit(z,y,sample_weight=w);return (sc,m),1,[]
    if x.ndim==2:mean=x.mean(0);std=np.maximum(x.std(0),1e-6)
    else:mean=float(x.mean());std=max(float(x.std()),1e-6)
    m=new_model(x.shape[1:],conf,mean,std);target=np.eye(3,dtype=np.float32)[y]
    if soft_targets is not None:
        st=soft_targets[trainix];st=np.tile(st,(3 if nbase is not None else 1,1));target=.5*target+.5*st
    cb=[];stop=None
    if epochs is None:
        stop=Stop(data[conf['repr']][valix],data['labels'][valix],data['fruits'][valix],data['ridges'][valix]);cb=[stop]
    m.fit(x,target,sample_weight=w,batch_size=64,epochs=epochs or 100,callbacks=cb,verbose=0)
    return m,int(epochs or stop.epoch),[] if stop is None else stop.history

def predict(model,x):
    if isinstance(model,tuple):
        sc,m=model
        if hasattr(m,'predict_proba'):return m.predict_proba(sc.transform(x)).astype(np.float32)
        return softmax(m.decision_function(sc.transform(x)),axis=1).astype(np.float32)
    return model.predict(x,batch_size=64,verbose=0)

def splits(data):
    folds=json.loads(Path('reports/portable_training/folds.json').read_text());out=[]
    groups=np.array(['CAL-040' if x=='CAL-041' else x for x in data['fruits']])
    for fold in folds:
        trainset=set(fold['train']);valset=set(fold['validation']);outer=np.isin(data['fruits'],list(trainset));validation=np.isin(data['fruits'],list(valset));ids=np.unique(groups[outer])
        yy=np.array([data['labels'][np.flatnonzero(groups==key)[0]] for key in ids])
        ti,vi=train_test_split(ids,test_size=.2,stratify=yy,random_state=73+fold['fold'])
        innertrain=outer&np.isin(groups,ti);innerval=outer&np.isin(groups,vi)
        assert not set(groups[innertrain])&set(groups[innerval])
        out.append((fold['fold'],np.flatnonzero(innertrain),np.flatnonzero(innerval),np.flatnonzero(outer),np.flatnonzero(validation)))
    write('nested_folds.json',[{'fold':k,'inner_train':sorted(set(data['fruits'][a])),'inner_validation':sorted(set(data['fruits'][b])),'outer_train':sorted(set(data['fruits'][c])),'outer_validation':sorted(set(data['fruits'][d]))} for k,a,b,c,d in out])
    return out

def main():
    gpu=tf.config.list_physical_devices('GPU');assert gpu
    for g in gpu:tf.config.experimental.set_memory_growth(g,True)
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
    data=read_data();folds=splits(data);results=[]
    configs=[c for c in CONFIGS if c['repr'] in data]
    write('candidate_grid.json',configs)
    for conf in configs:
        for fold,ti,vi,oi,ov in folds:
            dest=REP/f"{conf['name']}_fold{fold}.npz"
            if dest.exists():
                results.append(json.loads((REP/f"{conf['name']}_fold{fold}.json").read_text()));continue
            start=time.time();print('INNER',conf['name'],fold,len(ti),len(vi),flush=True)
            model,epoch,hist=fit(data,ti,vi,conf,42)
            write(f"{conf['name']}_fold{fold}_inner_history.json",hist)
            del model;gc.collect();print('OUTER_REFIT',conf['name'],fold,'epochs',epoch,flush=True)
            model,_,_=fit(data,oi,None,conf,42,epochs=epoch)
            p=predict(model,data[conf['repr']][ov]);pn=predict(model,data[conf['repr']+'_noise'][ov])
            clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],pn)
            rec={'candidate':conf['name'],'fold':fold,'epochs':epoch,'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1'],'seconds':time.time()-start}
            np.savez_compressed(dest,indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=pn)
            write(f"{conf['name']}_fold{fold}.json",rec);results.append(rec);write('development_results.json',results)
            print('OUTER_RESULT',json.dumps(rec),flush=True)
            if not isinstance(model,tuple):model.save(SCRATCH/f"{conf['name']}_fold{fold}.keras")
            del model;gc.collect()
    ranking=[]
    for c in configs:
        rr=[r for r in results if r['candidate']==c['name']]
        ranking.append({'candidate':c,'mean_robust_score':float(np.mean([r['robust_score'] for r in rr])),'mean_clean_f1':float(np.mean([r['clean']['macro_f1'] for r in rr])),'mean_noise_f1':float(np.mean([r['noise15db']['macro_f1'] for r in rr])),'std_robust_score':float(np.std([r['robust_score'] for r in rr])),'refit_epochs':int(np.median([r['epochs'] for r in rr]))})
    ranking.sort(key=lambda r:-r['mean_robust_score']);write('development_ranking.json',ranking)
    print('DEVELOPMENT_DONE',json.dumps(ranking),flush=True)
if __name__=='__main__':main()
