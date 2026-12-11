import os,json,hashlib,time
from pathlib import Path
import numpy as np,pandas as pd,soundfile as sf
from scipy.signal import butter,sosfilt,find_peaks
from scipy.stats import norm,beta
import tensorflow as tf
from coco.config import PipelineConfig
from coco.datasets import discover_dataset,group_stratified_split
from coco.preprocessing import preprocess_waveform,detect_onset,extract_tap_window,normalize_amplitude,highpass_filter
from coco.features import extract_log_mel
from coco.evaluation import compute_metrics,evaluate_fruit_level
os.chdir('/home/billy/CoCo')
out=Path('/tmp/coco-full-audit');cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml')
tr,va,te=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
dev=pd.concat([tr,va],ignore_index=True);rows=pd.concat([dev.assign(split='development'),te.assign(split='test')],ignore_index=True)
sos=butter(4,80/(16000/2),btype='highpass',output='sos').astype(np.float32)
it=tf.lite.Interpreter(model_path='artifacts/ensemble/model_float32.tflite',experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF,num_threads=1);it.allocate_tensors();ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index']
def predict(x):
 it.set_tensor(ii,x[None,...,None].astype(np.float32));it.invoke();return it.get_tensor(oi)[0].copy()
from coco.portable_frontend import energy_rms as rms_energy,portable_window as portable
records=[];testpcm=[];testlengths=[];testcut=[];basefeatures=[];cutfeatures=[];portfeatures=[];baseprobs=[];cutprobs=[];portprobs=[]
start=time.time()
for n,r in rows.iterrows():
 pcm,sr=sf.read(r.filepath,dtype='int16');assert sr==16000 and pcm.ndim==1 and 80<=len(pcm)<=48000
 x=pcm.astype(np.float32)/np.float32(32768)
 old=preprocess_waveform(x,cfg=cfg.audio);oldx=extract_log_mel(old,cfg=cfg.features)
 filtered=sosfilt(sos,x).astype(np.float32)
 energyonset=detect_onset(filtered,method='energy');oneway=normalize_amplitude(extract_tap_window(filtered,onset_sample=energyonset));onewayx=extract_log_mel(oneway,cfg=cfg.features)
 pw,ponset=portable(x);pf=extract_log_mel(pw,cfg=cfg.features)
 bp=predict(oldx);ap=predict(onewayx);pp=predict(pf)
 rms=rms_energy(filtered);peak=float(rms.max())
 peaks,_=find_peaks(rms,height=.4*peak,prominence=.2*peak,distance=150) if peak>1e-8 else ([],{})
 rec={'split':r.split,'fruit':r.coconut_id,'path':r.filepath,'sha256':hashlib.sha256(Path(r.filepath).read_bytes()).hexdigest(),'label':int(r.label),'sample_count':len(pcm),'candidate_events':len(peaks),'event_samples':[int(p)*16 for p in peaks],'energy_onset':int(energyonset),'portable_onset':int(ponset),'logmel_max_abs':float(np.abs(onewayx-oldx).max()),'logmel_mean_abs':float(np.abs(onewayx-oldx).mean()),'baseline_pred':int(bp.argmax()),'oneway_energy_pred':int(ap.argmax()),'portable_pred':int(pp.argmax()),'baseline_prob':bp.tolist(),'portable_prob':pp.tolist()}
 records.append(rec)
 if r.split=='test':
  cut=np.clip(np.rint(old*np.float32(32767)),-32768,32767).astype(np.int16)
  cf=extract_log_mel(cut.astype(np.float32)/np.float32(32768),cfg=cfg.features);cp=predict(cf)
  testpcm.append(np.pad(pcm,(0,48000-len(pcm))));testlengths.append(len(pcm));testcut.append(cut);basefeatures.append(oldx);cutfeatures.append(cf);portfeatures.append(pf);baseprobs.append(bp);cutprobs.append(cp);portprobs.append(pp)
 if (n+1)%50==0:print('processed',n+1,flush=True)
summary={}
for split in ('development','test'):
 rr=[r for r in records if r['split']==split]
 summary[split]={'records':len(rr),'fruits':len(set(r['fruit'] for r in rr)),'mean_record_logmel_mae':float(np.mean([r['logmel_mean_abs'] for r in rr])),'max_logmel_abs':max(r['logmel_max_abs'] for r in rr),'oneway_energy_label_changes':sum(r['baseline_pred']!=r['oneway_energy_pred'] for r in rr),'portable_label_changes':sum(r['baseline_pred']!=r['portable_pred'] for r in rr),'candidate_distribution':{str(k):sum(r['candidate_events']==k for r in rr) for k in sorted(set(r['candidate_events'] for r in rr))}}
summary['candidate_event_detector']={'rms_window':80,'hop':16,'height_relative_to_peak':.4,'prominence_relative_to_peak':.2,'min_distance_frames':150,'note':'Algorithmic candidate peaks, not human-verified exact tap counts; no threshold selection on labels.'}
summary['wilson_95']={};z=norm.ppf(.975)
for name,k,n in [('overall14of18',14,18),('mature2of5',2,5)]:
 p=k/n;den=1+z*z/n;mid=(p+z*z/(2*n))/den;half=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
 summary['wilson_95'][name]=[float(mid-half),float(mid+half)]
y=[];probs=[];fruits=[]
for f in sorted(Path('reports/architecture_search').glob('frequency_cnn_fold*_oof.npz')):
 d=np.load(f,allow_pickle=True);y.extend(d['labels']);probs.extend(d['probabilities']);fruits.extend(d['fruits'])
summary['oof_fruit']=evaluate_fruit_level(np.array(fruits),np.array(y),np.array(probs),cfg.class_names())
missing=sorted(set(f'CAL-{i:03d}' for i in range(1,130))-set(rows.coconut_id))
summary['sample_length_distribution']={str(k):sum(r['sample_count']==k for r in records) for k in sorted(set(r['sample_count'] for r in records))}
summary['missing_ids']=missing;summary['elapsed_seconds']=time.time()-start
summary['cut_pcm_label_changes_vs_baseline']=int(np.sum(np.argmax(cutprobs,1)!=np.argmax(baseprobs,1)))
(out/'audit.json').write_text(json.dumps(summary,indent=2));(out/'records.json').write_text(json.dumps(records,indent=2))
np.savez_compressed(out/'pipeline_fixtures.npz',pcm=np.array(testpcm),pcm_lengths=np.array(testlengths),cut_pcm=np.array(testcut),baseline_features=np.array(basefeatures),cut_features=np.array(cutfeatures),portable_features=np.array(portfeatures),baseline_probs=np.array(baseprobs),cut_probs=np.array(cutprobs),portable_probs=np.array(portprobs),sos=sos,test_fruits=te.coconut_id.to_numpy().astype(str),test_labels=te.label.to_numpy(),portable_onsets=np.array([r['portable_onset'] for r in records if r['split']=='test']))
print(json.dumps(summary,indent=2),flush=True)
