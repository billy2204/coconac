"""Train/validate portable-front-end float32 models on Windows/WSL CUDA.

Architecture/data variants are selected on grouped development CV. The existing
18-fruit test is opened only after selection and refit are locked. It remains a
historically reused test, not independent device-domain confirmation.
"""
from __future__ import annotations
import os,json,time,hashlib,zlib
from dataclasses import asdict
import yaml
from pathlib import Path
import numpy as np,pandas as pd,soundfile as sf
from scipy.signal import sosfilt,find_peaks
import tensorflow as tf
from sklearn.model_selection import StratifiedKFold
from coco.config import PipelineConfig
from coco.datasets import discover_dataset,group_stratified_split,verify_no_group_leakage
from coco.portable_frontend import SOS,energy_rms,portable_window
from coco.preprocessing import extract_tap_window,normalize_amplitude
from coco.features import extract_log_mel
from coco.augmentation import augment_waveform
from coco.models.cnn import build_small_cnn
from coco.evaluation import compute_metrics,evaluate_fruit_level
from coco.export_tflite import export_tflite_float32,export_c_array

ROOT=Path(__file__).resolve().parents[1]
REP=ROOT/'reports/portable_training';OUT=ROOT/'artifacts/portable_training'
CANDIDATES=[{'name':'first_frequency','events':'first','channels':[8,16,32]}, {'name':'multi_frequency','events':'multi','channels':[8,16,32]}, {'name':'multi_wider','events':'multi','channels':[16,24,32]}]

def write(name,data):
    (REP/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')

def prepare(frame,cfg):
    windows=[];labels=[];fruits=[];first=[];manifest=[]
    for r in frame.itertuples():
        pcm,sr=sf.read(r.filepath,dtype='int16');assert sr==16000 and pcm.ndim==1
        signal=pcm.astype(np.float32)/np.float32(32768)
        w,onset=portable_window(signal)
        filtered=sosfilt(SOS,signal).astype(np.float32);rms=energy_rms(filtered)
        peaks,_=find_peaks(rms,height=.4*float(rms.max()),prominence=.2*float(rms.max()),distance=150)
        onsets=[onset];threshold=max(np.float32(1e-7),np.float32(.15)*rms.max())
        for peak in peaks:
            k=int(peak)
            while k>0 and rms[k-1]>=threshold:k-=1
            at=k*16
            if all(abs(at-other)>80 for other in onsets) and len(onsets)<7:onsets.append(at)
        for j,at in enumerate(onsets):
            window=w if j==0 else normalize_amplitude(extract_tap_window(filtered,onset_sample=at))
            if not np.any(window):continue
            windows.append(window);labels.append(int(r.label));fruits.append(str(r.coconut_id));first.append(j==0)
            manifest.append({'fruit':str(r.coconut_id),'label':int(r.label),'source':str(r.filepath),'source_sha256':hashlib.sha256(Path(r.filepath).read_bytes()).hexdigest(),'onset':int(at),'first':j==0})
    return np.array(windows,np.float32),np.array(labels),np.array(fruits),np.array(first,bool),manifest

def duplicate_groups(frame):
    parent={str(x):str(x) for x in frame.coconut_id.unique()}
    def root(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]];x=parent[x]
        return x
    hashes={};duplicates=[];source_hash={}
    for row in frame.itertuples():
        key=str(row.coconut_id);digest=hashlib.sha256(Path(row.filepath).read_bytes()).hexdigest();source_hash[str(row.filepath)]=digest
        if digest in hashes:
            other=hashes[digest]
            if other!=key:
                a,b=root(key),root(other);parent[max(a,b)]=min(a,b)
                duplicates.append({'fruits':[other,key],'sha256':digest})
        else:hashes[digest]=key
    return {key:root(key) for key in parent},source_hash,duplicates

def features(windows,cfg):
    return np.stack([extract_log_mel(w,cfg=cfg.features) for w in windows])[...,None]

def training_arrays(windows,labels,fruits,cfg,seed):
    rng=np.random.default_rng(seed);xx=[features(windows,cfg)]
    for _ in range(4):
        augmented=[normalize_amplitude(augment_waveform(w,cfg.augmentation,rng=rng)) for w in windows]
        xx.append(features(augmented,cfg))
    x=np.concatenate(xx);y=np.tile(labels,5);f=np.tile(fruits,5)
    counts=pd.Series(f).value_counts().to_dict();fruit_labels={key:int(y[np.flatnonzero(f==key)[0]]) for key in counts}
    class_counts=np.bincount(list(fruit_labels.values()),minlength=3)
    weights=np.array([1/(counts[key]*class_counts[fruit_labels[key]]) for key in f],np.float32)
    weights*=len(weights)/weights.sum()
    assert np.isfinite(x).all() and np.isfinite(weights).all()
    return x,y,weights

def fruit_arrays(f,y,p):
    ids=np.unique(f);return np.array([int(y[np.flatnonzero(f==key)[0]]) for key in ids]),np.array([p[f==key].mean(0) for key in ids])

class FruitEarlyStop(tf.keras.callbacks.Callback):
    def __init__(self,x,y,f,patience=14):
        super().__init__();self.x=x;self.y=y;self.f=f;self.patience=patience;self.best=-1.;self.loss=float('inf');self.wait=0;self.epoch=0;self.weights=None;self.history=[]
    def on_epoch_end(self,epoch,logs=None):
        p=self.model.predict(self.x,verbose=0);y,fp=fruit_arrays(self.f,self.y,p)
        from sklearn.metrics import f1_score
        score=float(f1_score(y,fp.argmax(1),labels=[0,1,2],average='macro',zero_division=0));loss=float(-np.log(np.clip(fp[np.arange(len(y)),y],1e-7,1)).mean())
        self.history.append({'epoch':epoch+1,'fruit_macro_f1':score,'fruit_cross_entropy':loss})
        if score>self.best+1e-7 or (abs(score-self.best)<=1e-7 and loss<self.loss):
            self.best=score;self.loss=loss;self.epoch=epoch+1;self.weights=self.model.get_weights();self.wait=0
        else:self.wait+=1
        if (epoch+1)%10==0:print('EPOCH',epoch+1,'fruit_f1',round(score,4),'best',round(self.best,4),flush=True)
        if self.wait>=self.patience:self.model.stop_training=True
    def on_train_end(self,logs=None):
        if self.weights is not None:self.model.set_weights(self.weights)

def main():
    os.chdir(ROOT);REP.mkdir(exist_ok=True);OUT.mkdir(exist_ok=True)
    gpu=tf.config.list_physical_devices('GPU');assert gpu,'Windows/WSL CUDA GPU required'
    for g in gpu:tf.config.experimental.set_memory_growth(g,True)
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
    cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml')
    train,val,test=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
    verify_no_group_leakage([train,val,test]);dev=pd.concat([train,val],ignore_index=True)
    plan={'candidates':CANDIDATES,'selection':'mean 3-fold development fruit macro-F1 on first portable-v1 window from each of three recordings; tie: mean fruit cross entropy','primary_inference_frontend':'portable-v1 first-event; matches existing chip implementation','extra_event_use':'training only, plus exploratory multi-event test report after lock','augmentation':'four copies, train fold only; shift/noise/gain then peak-normalize; white noise only','weighting':'equal total weight per fruit within class; equal class total weight','folds':3,'fold_seed':42,'training_seed':42,'max_epochs':80,'patience':14,'refit_seeds':[42,17,73],'refit_epochs':'median best epoch of selected candidate across folds','old_test_fruits':sorted(test.coconut_id.unique().tolist()),'no_int8':True,'no_new_microphone_data':True,'historical_test_reused':True}
    assert dev.groupby('coconut_id').label.nunique().max()==1
    _,all_hashes,_=duplicate_groups(pd.concat([dev,test],ignore_index=True))
    dev_hashes={all_hashes[str(p)] for p in dev.filepath};test_hashes={all_hashes[str(p)] for p in test.filepath}
    assert not dev_hashes&test_hashes, 'Identical WAV crosses development/test boundary'
    groups,source_hash,duplicates=duplicate_groups(dev)
    plan['duplicate_grouping']={'connected_by_identical_wav_sha256':duplicates,'independent_split_groups':len(set(groups.values()))}
    write('experiment_plan.json',plan)
    W,Y,F,ISFIRST,manifest=prepare(dev,cfg);X=features(W,cfg);write('development_events.json',manifest)
    print('DEVELOPMENT',len(dev),'recordings',len(W),'event windows',len(set(F)),'fruits',flush=True)
    fruit=dev.groupby('coconut_id',as_index=False).label.first();fruit['group']=fruit.coconut_id.map(groups)
    assert fruit.groupby('group').label.nunique().max()==1
    split_groups=fruit.groupby('group',as_index=False).label.first();results=[];fold_manifest=[]
    for fold,(ti,vi) in enumerate(StratifiedKFold(3,shuffle=True,random_state=42).split(split_groups,split_groups.label)):
        train_groups=set(split_groups.iloc[ti]['group']);val_groups=set(split_groups.iloc[vi]['group'])
        tids=set(fruit[fruit['group'].isin(train_groups)].coconut_id);vids=set(fruit[fruit['group'].isin(val_groups)].coconut_id)
        th={source_hash[str(p)] for p in dev[dev.coconut_id.isin(tids)].filepath};vh={source_hash[str(p)] for p in dev[dev.coconut_id.isin(vids)].filepath};assert not th&vh
        assert not tids&vids and not (tids|vids)&set(test.coconut_id)
        fold_manifest.append({'fold':fold,'train':sorted(tids),'validation':sorted(vids)})
        validation=np.isin(F,list(vids))&ISFIRST
        for candidate in CANDIDATES:
            tf.keras.backend.clear_session();tf.keras.utils.set_random_seed(42)
            mask=np.isin(F,list(tids))&(ISFIRST if candidate['events']=='first' else True)
            xt,yt,sw=training_arrays(W[mask],Y[mask],F[mask],cfg,100+fold)
            model=build_small_cnn(channels=tuple(candidate['channels']),head='frequency',dropout_rate=.3,learning_rate=.0007,input_mean=float(xt.mean()),input_std=float(xt.std()))
            cb=FruitEarlyStop(X[validation],Y[validation],F[validation]);start=time.time()
            print('TRAIN',fold,candidate['name'],'events',int(mask.sum()),'augmented',len(yt),'params',model.count_params(),flush=True)
            model.fit(xt,yt,sample_weight=sw,batch_size=32,epochs=80,validation_data=(X[validation],Y[validation]),callbacks=[cb,tf.keras.callbacks.ReduceLROnPlateau(monitor='val_loss',factor=.5,patience=7,min_lr=1e-5)],verbose=0)
            p=model.predict(X[validation],verbose=0)
            metrics=evaluate_fruit_level(F[validation],Y[validation],p,cfg.class_names())
            result={'fold':fold,'candidate':candidate['name'],'fruit_macro_f1':metrics['macro_f1'],'fruit_accuracy':metrics['accuracy'],'fruit_cross_entropy':cb.loss,'best_epoch':cb.epoch,'seconds':time.time()-start,'parameters':model.count_params(),'validation_fruit_metrics':metrics}
            results.append(result);write('cv_results.json',results);write(f'{candidate["name"]}_fold{fold}_history.json',cb.history)
            np.savez_compressed(REP/f'{candidate["name"]}_fold{fold}_oof.npz',fruits=F[validation].astype(str),labels=Y[validation],probabilities=p)
            print('CV_RESULT',json.dumps(result),flush=True)
    write('folds.json',fold_manifest)
    ranked=[]
    for candidate in CANDIDATES:
        rr=[r for r in results if r['candidate']==candidate['name']]
        ranked.append({'candidate':candidate,'mean_fruit_macro_f1':float(np.mean([r['fruit_macro_f1'] for r in rr])),'std_fruit_macro_f1':float(np.std([r['fruit_macro_f1'] for r in rr])),'mean_fruit_cross_entropy':float(np.mean([r['fruit_cross_entropy'] for r in rr])),'refit_epochs':int(np.median([r['best_epoch'] for r in rr]))})
    ranked.sort(key=lambda r:(-r['mean_fruit_macro_f1'],r['mean_fruit_cross_entropy']))
    choice=ranked[0];write('selection_locked.json',{'ranking':ranked,'selected':choice,'test_opened_for_this_run':False})
    print('SELECTION_LOCKED',json.dumps(choice),flush=True)
    candidate=choice['candidate'];mask=ISFIRST if candidate['events']=='first' else np.ones(len(Y),bool)
    xt,yt,sw=training_arrays(W[mask],Y[mask],F[mask],cfg,777);members=[]
    for seed in (42,17,73):
        tf.keras.utils.set_random_seed(seed)
        model=build_small_cnn(channels=tuple(candidate['channels']),head='frequency',dropout_rate=.3,learning_rate=.0007,input_mean=float(xt.mean()),input_std=float(xt.std()))
        model.name=f'portable_member_{seed}'
        model.fit(xt,yt,sample_weight=sw,batch_size=32,epochs=choice['refit_epochs'],verbose=0)
        model.save(OUT/f'member_{seed}.keras');members.append(model);print('REFIT_DONE',seed,flush=True)
    inp=tf.keras.Input(shape=(40,20,1),name='portable_log_mel')
    model=tf.keras.Model(inp,tf.keras.layers.Average()([m(inp,training=False) for m in members]),name='portable_float32_ensemble')
    model.save(OUT/'cnn_model.keras');model_path=export_tflite_float32(model,OUT/'model_float32.tflite')
    b=model_path.read_bytes();(OUT/'model_float32.tflite.zlib').write_bytes(zlib.compress(b,9));export_c_array(model_path,OUT/'esp32/model_data.h',OUT/'esp32/model_data.cc')
    cfg.training.dropout_rate=.3;cfg.training.learning_rate=.0007;cfg.training.epochs=choice['refit_epochs'];cfg.training.cnn_channels=tuple(candidate['channels']);cfg.augmentation.esc50_prob=0.0
    (OUT/'config.yaml').write_text(yaml.safe_dump(asdict(cfg),sort_keys=False))
    manifest={'frontend_id':'portable-v1','class_names':list(cfg.class_names()),'models':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (model_path,OUT/'cnn_model.keras')},'precision':'float32','status':'research_candidate_not_promoted','selection_report':'../../reports/portable_training/selection_locked.json'}
    (OUT/'model_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    # Open the frozen historical test only after the selection/refit protocol is fixed.
    TW,TY,TF,TFIRST,tm=prepare(test,cfg);TX=features(TW,cfg);write('test_events.json',tm)
    it=tf.lite.Interpreter(model_path=str(model_path),experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors()
    assert not any(v['dtype'] in (np.int8,np.uint8,np.int16) for v in it.get_tensor_details())
    ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index'];tp=[]
    for x in TX:it.set_tensor(ii,x[None]);it.invoke();tp.append(it.get_tensor(oi)[0].copy())
    tp=np.array(tp);kp=model.predict(TX,verbose=0)
    assert np.max(np.abs(kp-tp))<1e-4 and np.array_equal(kp.argmax(1),tp.argmax(1))
    baseline=tf.lite.Interpreter(model_path='artifacts/ensemble/model_float32.tflite',experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);baseline.allocate_tensors();bi=baseline.get_input_details()[0]['index'];bo=baseline.get_output_details()[0]['index'];bp=[]
    for x in TX[TFIRST]:baseline.set_tensor(bi,x[None]);baseline.invoke();bp.append(baseline.get_tensor(bo)[0].copy())
    bp=np.array(bp)
    report={'selection':choice,'ranking':ranked,'gpu':[str(g) for g in gpu],'development_fruits':len(set(F)),'development_events':len(W),'split_groups':len(set(groups.values())),'duplicate_groups':duplicates,'test_fruits':len(set(TF)),'test_recordings':int(TFIRST.sum()),'selected_first_event_tap':compute_metrics(TY[TFIRST],tp[TFIRST].argmax(1),cfg.class_names()),'selected_first_event_fruit':evaluate_fruit_level(TF[TFIRST],TY[TFIRST],tp[TFIRST],cfg.class_names()),'baseline_portable_first_event_tap':compute_metrics(TY[TFIRST],bp.argmax(1),cfg.class_names()),'baseline_portable_first_event_fruit':evaluate_fruit_level(TF[TFIRST],TY[TFIRST],bp,cfg.class_names()),'selected_multi_event_fruit_exploratory':evaluate_fruit_level(TF,TY,tp,cfg.class_names()),'model_bytes':len(b),'lossless_bytes':len(zlib.compress(b,9)),'model_sha256':hashlib.sha256(b).hexdigest(),'keras_vs_tflite_max_error':float(np.max(np.abs(kp-tp))),'parameters':model.count_params(),'limitations':['Historically reused 18-fruit test; one premature fruit.','No independent target-microphone recordings.','Extra events are algorithmic candidates, not human-confirmed taps.','One shared WAV joins CAL-040/CAL-041 into one split group; 109 fruit IDs but108 split groups.','CV fold used for early stopping and model selection; not outer unbiased CV.','No new confidence calibration or 5-to-7 tap accuracy claim.','New model not installed on ESP32 by this training script.']}
    report['baseline_original_frontend_historical']=json.loads(Path('reports/esp32s3_float/comparison.json').read_text())['full_float32_fruit']
    write('evaluation_summary.json',report)
    np.savez_compressed(OUT/'verification_vectors.npz',inputs=TX[TFIRST],probabilities=tp[TFIRST],fruits=TF[TFIRST].astype(str),labels=TY[TFIRST])
    print('TRAINING_COMPLETED',json.dumps(report),flush=True)
if __name__=='__main__':main()
