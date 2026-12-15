"""Compare fixed two-model policies on fruit-disjoint development folds.
Refit the legacy architecture per fold. Never score its full-dev weights on validation.
"""
from pathlib import Path
import json, hashlib
import numpy as np
import tensorflow as tf
from coco.models.cnn import build_small_cnn, compute_balanced_class_weights
from coco.config import PipelineConfig
from coco.augmentation import augment_waveform
from coco.preprocessing import preprocess_file
from coco.features import extract_log_mel
from research_robust_models import fruit_probs, metric

R = Path('reports/antigravity_resume')
C = Path('../CoCo-training-cache/antigravity-resume-20261213')
D = Path('../CoCo-training-cache/dual-core')
OUT = Path('reports/dual_core')
cfg = PipelineConfig.from_yaml('artifacts/ensemble/config.yaml')
rows = json.loads((R/'development_events.json').read_text())
files = {r['source']:r for r in rows}
folds = json.loads((R/'folds.json').read_text())
gpu = tf.config.list_physical_devices('GPU')
assert gpu
for g in gpu:
    tf.config.experimental.set_memory_growth(g,True)
tf.config.experimental.enable_tensor_float_32_execution(False)
tf.config.threading.set_intra_op_parallelism_threads(4)
tf.config.threading.set_inter_op_parallelism_threads(2)
def mel(w):
    return extract_log_mel(w,cfg=cfg.features)[...,None]
for p,r in files.items():
    assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==r['source_sha256']
print("Preparing training inputs",flush=True)
waves = {p:preprocess_file(p,cfg.audio) for p in sorted(files)}
dev=np.load(C/'development_events.npz')
assert [r['fruit'] for r in rows]==list(dev['fruits'])
valid=np.stack([mel(w) for w in dev['waves']])
noisy=np.stack([mel(w) for w in np.load(C/'development_noise_waves.npy')])
results=[]
for fold in folds:
    i=fold['fold']
    s=np.load(R/f'Spatial8k_fold{i}.npz')
    train=[p for p in waves if files[p]['fruit'] in fold['outer_train']]
    ix=s['indices']
    assert set(s['fruits'])==set(fold['outer_validation'])
    assert not set(fold['outer_train'])&set(s['fruits'])
    assert not {files[p]['source_sha256'] for p in train}&{rows[k]['source_sha256'] for k in ix}
    assert np.array_equal(s['labels'],dev['labels'][ix])
    assert np.array_equal(s['fruits'],dev['fruits'][ix])
    x=[mel(waves[p]) for p in train]
    for k in range(4):
        rng=np.random.default_rng(100+k)
        x.extend(mel(augment_waveform(waves[p],cfg.augmentation,rng=rng)) for p in train)
    x=np.array(x,np.float32)
    y=np.tile([files[p]['label'] for p in train],5)
    predictions=[]
    for seed in (42,17,73):
        print('train',i,seed,flush=True)
        tf.keras.backend.clear_session()
        tf.keras.utils.set_random_seed(seed)
        model=build_small_cnn(head='frequency',dropout_rate=.3,learning_rate=.0007,
                              input_mean=float(x.mean()),input_std=float(x.std()))
        model.fit(x,y,batch_size=32,epochs=23,verbose=0,class_weight=compute_balanced_class_weights(y,3))
        predictions.append(model.predict(np.concatenate([valid[ix],noisy[ix]]),verbose=0))
    old=np.mean(predictions,axis=0)
    np.savez_compressed(D/f'legacy_fold{i}.npz',predictions=old,indices=ix)
    f,r,y=s['fruits'],s['ridges'],s['labels']
    for scenario,a,b in [('clean',s['probabilities'],old[:len(ix)]),
                         ('noise15',s['noisy_probabilities'],old[len(ix):])]:
        ids,fa=fruit_probs(f,r,a)
        _,fb=fruit_probs(f,r,b)
        truth=np.array([y[np.flatnonzero(f==key)[0]] for key in ids])
        agree=fa.argmax(1)==fb.argmax(1)
        item=dict(fold=i,scenario=scenario,fruits=len(ids),
                  agree=int(agree.sum()),both_wrong=int((agree&(truth!=fa.argmax(1))).sum()),
                  spatial_only_correct=int((~agree&(truth==fa.argmax(1))).sum()),
                  legacy_only_correct=int((~agree&(truth==fb.argmax(1))).sum()))
        for name,prob in [('spatial',a),('legacy',b),('equal',(a+b)/2),('spatial75',.75*a+.25*b)]:
            item[name]=metric(y,f,r,prob)
        results.append(item)
        print(scenario,item['agree'],[round(item[k]['macro_f1'],4) for k in ('spatial','legacy','equal','spatial75')],flush=True)
scores={}
for name in ('spatial','legacy','equal','spatial75'):
    clean,noise=[float(np.mean([row[name]['macro_f1'] for row in results if row['scenario']==sc])) for sc in ('clean','noise15')]
    scores[name]=dict(clean=clean,noise=noise,weighted=.7*clean+.3*noise)
print(scores,flush=True)
(OUT/'validation.json').write_text(json.dumps(dict(
    scope="Development only, frequency architecture refit per fold on hybrid preprocessing, evaluated on shared causal windows with Spatial8k. No live gate or 5-7 policy. Noise added after cutting. No historical test.",
    folds=results,mean_macro_f1=scores),indent=2)+'\n')
