"""Refit locked development winner, losslessly pack F32, then historical-test audit."""
from pathlib import Path
import hashlib,json,zlib
import numpy as np,pandas as pd
import tensorflow as tf
from train_antigravity_resume import R,C,prepare,fit,logmel,metric,PipelineConfig,discover_dataset,group_stratified_split
O=Path('artifacts/antigravity_resume');O.mkdir(parents=True,exist_ok=True)
def write(path,obj):path.write_text(json.dumps(obj,indent=2,default=str)+'\n')
def predict(it,x):
    ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index'];out=[]
    for a in x:
        it.set_tensor(ii,a[None].astype(np.float32));it.invoke();out.append(it.get_tensor(oi)[0].copy())
    return np.array(out)
def main():
    marker=R/'historical_test_opened.json'
    if marker.exists():raise RuntimeError('Historical evaluation already opened; inspect saved outputs instead of repeating selection')
    # Match F32 reference arithmetic; GPU TF32 caused a false parity failure.
    tf.config.experimental.enable_tensor_float_32_execution(False)
    for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
    lockpath=R/'selection_locked.json';lockbytes=lockpath.read_bytes();lock=json.loads(lockbytes);selected=lock['selected'];conf=selected['candidate']
    data=np.load(C/'development_events.npz');a={k:data[k] for k in data.files};x=np.stack([logmel(w,conf['fmax']) for w in a['waves']])[...,None]
    if (C/'final_model.keras').exists():model=tf.keras.models.load_model(C/'final_model.keras')
    else:
        model,_,_=fit(a,x,np.arange(len(x)),conf,42,epochs=selected['refit_epochs']);model.save(C/'final_model.keras')
    @tf.function(input_signature=[tf.TensorSpec([1,40,20,1],tf.float32,name='log_mel')])
    def serve(x):return model(x,training=False)
    from tensorflow.python.framework.convert_to_constants import convert_variables_to_constants_v2
    frozen=convert_variables_to_constants_v2(serve.get_concrete_function())
    converter=tf.lite.TFLiteConverter.from_concrete_functions([frozen]);converter.optimizations=[]
    raw=converter.convert();(O/'model_float32.tflite').write_bytes(raw);packed=zlib.compress(raw,9);assert zlib.decompress(packed)==raw;(O/'model_float32.tflite.zlib').write_bytes(packed)
    it=tf.lite.Interpreter(model_content=raw,experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors()
    assert not any(t['dtype'] in (np.int8,np.uint8,np.int16) for t in it.get_tensor_details())
    p=predict(it,x);kp=model.predict(x,verbose=0);error=float(abs(p-kp).max());print('EXPORT_PARITY',error,'labels',int((p.argmax(1)!=kp.argmax(1)).sum()),flush=True);assert error<1e-4 and np.array_equal(p.argmax(1),kp.argmax(1))
    manifest={'precision':'float32','compression':'lossless zlib; F32 weights restored bit-exact at boot','candidate':conf,'epochs':selected['refit_epochs'],'seed':42,'parameters':model.count_params(),'model_bytes':len(raw),'lossless_bytes':len(packed),'model_sha256':hashlib.sha256(raw).hexdigest(),'selection_lock_sha256':hashlib.sha256(lockbytes).hexdigest(),'keras_vs_tflite_max_error':error,'operators':[o['op_name'] for o in it._get_ops_details()],'frontend':'causal-multi-event-v3','input_shape':[1,40,20,1],'class_names':['premature','mature','overmature'],'aggregation':'mean within recording, then mean recordings per fruit','status':'experimental_pending_historical_evaluation_and_hardware_parity','historical_test_opened_at_export':False}
    write(O/'model_manifest.json',manifest);print('EXPORTED',json.dumps(manifest),flush=True)
    # This marker is written before any held-out file is decoded.
    write(marker,{'selection_lock_sha256':manifest['selection_lock_sha256'],'purpose':'one historical audit after architecture/epoch lock, not independent new-data evidence'})
    cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml');_,_,test=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
    a=prepare(test,'historical_test');xx=np.stack([logmel(w,conf['fmax']) for w in a['waves']])[...,None];pp=predict(it,xx);score=metric(a['labels'],a['fruits'],a['ridges'],pp)
    event_manifest=json.loads((R/'historical_test_events.json').read_text());seen=set();first=[]
    for i,r in enumerate(event_manifest):
        if r['source'] not in seen:seen.add(r['source']);first.append(i)
    ix=np.array(first);firstscore=metric(a['labels'][ix],a['fruits'][ix],a['ridges'][ix],pp[ix]);eligible=score['accuracy']>=14/18 and score['macro_f1']>=.6822
    result={'all_events_ridge_balanced':score,'first_event_per_recording':firstscore,'recordings':len(test),'event_windows':len(xx),'old_baseline_fruit_accuracy':14/18,'old_baseline_macro_f1':.6822222222222223,'accuracy_gate_passed':bool(eligible),'promotion':'pending_hardware_parity' if eligible else 'not_promoted_keep_verified_baseline','limitation':'Historical 18 fruits were reused by prior experiments; target microphone and hand-tap accuracy unmeasured'}
    np.savez_compressed(C/'historical_verification.npz',inputs=xx,probabilities=pp,windows=a['waves'],labels=a['labels'],fruits=a['fruits'],ridges=a['ridges'])
    write(R/'historical_test_results.json',result);print('HISTORICAL_RESULT',json.dumps(result),flush=True)
if __name__=='__main__':main()
