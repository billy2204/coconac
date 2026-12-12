"""One historical test evaluation after final selection/export; never searches models."""
from pathlib import Path
import json,hashlib
import numpy as np
import tensorflow as tf
from scipy.special import softmax
from research_robust_models import REP,CACHE,read_data
from select_robust_candidate import aggregate,scores
OUT=Path('artifacts/robust_research/selected');LOCK=REP/'selection_locked.json'
assert not (REP/'historical_test_evaluation.json').exists(),'Historical evaluation already exists; no repeated tuning'
lock=json.loads(LOCK.read_text());manifest=json.loads((OUT/'model_manifest.json').read_text());paper=manifest['frontend_id']=='robust-highband-frame-v2';prefix='paper_test' if paper else 'test'
data=read_data(prefix);x=data['mel32' if manifest['sample_rate']==32000 else 'mel16'];xn=data['mel32_noise' if manifest['sample_rate']==32000 else 'mel16_noise']
it=tf.lite.Interpreter(model_path=str(OUT/'model_float32.tflite'),experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors();ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index']
def run(x):
    pp=[]
    for a in x:it.set_tensor(ii,a[None]);it.invoke();pp.append(it.get_tensor(oi)[0].copy())
    return np.array(pp)
p=run(x);n=run(xn);rule=manifest['aggregation'];ids,fp=aggregate(data['fruits'],data['ridges'],p,rule);_,fn=aggregate(data['fruits'],data['ridges'],n,rule);y=np.array([data['labels'][np.flatnonzero(data['fruits']==f)[0]] for f in ids]);cal=softmax(np.log(np.clip(fp,1e-7,1))/manifest['temperature'],axis=1)
policy=manifest['empirical_oof_rejection_policy'];accepted=np.zeros(len(ids),bool) if policy is None else cal.max(1)>=policy['threshold']
rows=[{'fruit':str(f),'true_label':int(t),'prediction':int(z.argmax()),'probabilities':z.tolist(),'calibrated_probabilities':c.tolist(),'accepted_under_empirical_policy':bool(a)} for f,t,z,c,a in zip(ids,y,fp,cal,accepted)]
report={'selection_sha256':hashlib.sha256(LOCK.read_bytes()).hexdigest(),'model_sha256':manifest['models']['model_float32.tflite'],'candidate':manifest['candidate'],'event_windows':len(x),'source_recordings':len(set(zip(data['fruits'],data['ridges']))),'fruit_count':len(ids),'clean':scores(y,fp),'noise15db_synthetic':scores(y,fn),'calibration_policy':policy,'accepted':int(accepted.sum()),'coverage':float(accepted.mean()),'accepted_errors':int((fp.argmax(1)[accepted]!=y[accepted]).sum()),'fruit_predictions':rows,'limitations':['Historically reused18-fruit test, not new confirmation.','Only1 premature fruit.','Overlapping frame candidates are not independent physical taps.','Synthetic stress is post-segmentation corruption, not target microphone QA.','Policy calibrated after model selection on development OOF, not independent.','Gõ bằng tay target domain not yet recorded.']}
(REP/'historical_test_evaluation.json').write_text(json.dumps(report,indent=2)+'\n')
# One distinct first selected frame for each of54 real source recordings, not duplicated taps.
first=[];seen=set()
for j,(f,r) in enumerate(zip(data['fruits'],data['ridges'])):
    if (f,r) not in seen:first.append(j);seen.add((f,r))
assert len(first)==54
v=np.array(first);waves=data['waves32' if manifest['sample_rate']==32000 else 'waves16'][v]
np.savez_compressed(CACHE/'hardware_verification.npz',inputs=x[v],probabilities=p[v],pcm_windows=waves,fruits=data['fruits'][v],labels=data['labels'][v],ridges=data['ridges'][v])
np.savez_compressed(REP/'historical_event_predictions.npz',fruits=data['fruits'],ridges=data['ridges'],labels=data['labels'],probabilities=p,noisy_probabilities=n)
print('HISTORICAL_TEST_DONE',json.dumps(report),flush=True)
