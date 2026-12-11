"""Refit the locked CNN on development and export float32, without opening test."""
from pathlib import Path
import json,hashlib,zlib
import numpy as np
import tensorflow as tf
from research_robust_models import REP,read_data,fit,CONFIGS
from coco.export_tflite import export_tflite_float32,export_c_array
OUT=Path('artifacts/robust_research/selected');OUT.mkdir(parents=True,exist_ok=True)
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
lock=json.loads((REP/'selection_locked.json').read_text());name=lock['selected_deployable']['name'];base=name.removesuffix('_ensemble')
configs=CONFIGS+json.loads((REP/'frame_candidate_grid.json').read_text());conf=next(c for c in configs if c['name']==base)
assert conf['model']=='cnn','Exporter handles selected CNN only; do not silently substitute another winner'
prefix='paper_development' if base.startswith('paper_') else 'development';data=read_data(prefix);ix=np.arange(len(data['labels']));members=[]
for seed in lock['ensemble_seeds']:
    model,_,_=fit(data,ix,None,conf,seed,epochs=lock['refit_epochs']);model.name=f'robust_member_{seed}';model.save(OUT/f'member_{seed}.keras');members.append(model);print('FINAL_REFIT',seed,lock['refit_epochs'],flush=True)
if len(members)==1:model=members[0]
else:
    inp=tf.keras.Input(shape=data[conf['repr']].shape[1:],name='robust_log_mel')
    model=tf.keras.Model(inp,tf.keras.layers.Average()([m(inp,training=False) for m in members]),name='robust_float32_ensemble')
model.save(OUT/'cnn_model.keras');path=export_tflite_float32(model,OUT/'model_float32.tflite');b=path.read_bytes();packed=zlib.compress(b,9);(OUT/'model_float32.tflite.zlib').write_bytes(packed)
assert zlib.decompress(packed)==b
export_c_array(path,OUT/'esp32/model_data.h',OUT/'esp32/model_data.cc')
it=tf.lite.Interpreter(model_path=str(path),experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors();assert not any(t['dtype'] in (np.int8,np.uint8,np.int16) for t in it.get_tensor_details())
ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index'];indices=np.linspace(0,len(ix)-1,54,dtype=int);x=data[conf['repr']][indices];kp=model.predict(x,verbose=0);p=[]
for a in x:it.set_tensor(ii,a[None]);it.invoke();p.append(it.get_tensor(oi)[0].copy())
p=np.array(p);err=float(abs(kp-p).max());assert err<1e-4 and np.array_equal(kp.argmax(1),p.argmax(1))
np.savez_compressed(OUT/'development_verification.npz',inputs=x,probabilities=p,fruits=data['fruits'][indices],labels=data['labels'][indices])
sr=16000 if conf['repr']=='mel16' else 32000;frames=x.shape[2]
manifest={'frontend_id':'robust-highband-frame-v2' if base.startswith('paper_') else 'robust-event-v2','candidate':name,'class_names':['premature','mature','overmature'],'sample_rate':sr,'window_samples':int(sr*frames/100),'feature_shape':list(x.shape[1:]),'n_mels':x.shape[1],'n_fft':512 if sr==16000 else 1024,'win_length':sr//40,'hop_length':sr//100,'fmin':80,'fmax':8000 if sr==16000 else 15000,'log_eps':1e-6,'precision':'float32','models':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [path,OUT/'cnn_model.keras']},'model_bytes':len(b),'lossless_bytes':len(packed),'parameters':model.count_params(),'seeds':lock['ensemble_seeds'],'epochs':lock['refit_epochs'],'aggregation':lock['selected_deployable']['aggregation'],'temperature':lock['temperature'],'empirical_oof_rejection_policy':lock['empirical_oof_rejection_policy'],'calibration_scope':'selected development OOF only, not target-microphone calibrated','keras_vs_tflite_max_error':err,'operators':[o['op_name'] for o in it._get_ops_details()],'deployment_status':'research_candidate_not_field_validated','historical_test_not_opened_at_export':True}
(OUT/'model_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');(REP/'export_summary.json').write_text(json.dumps(manifest,indent=2)+'\n');print('EXPORT_DONE',json.dumps(manifest),flush=True)
