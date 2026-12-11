"""Run the locked highband research model on one or more recordings of ONE fruit."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np,soundfile as sf
from scipy.special import softmax
from coco.robust_frontend import highband_frames,logmel_window
from coco.export_tflite import run_tflite_inference

def main():
    p=argparse.ArgumentParser();p.add_argument('wavs',nargs='+',help='Recordings of one fruit; never mix fruit IDs');p.add_argument('--model-dir',default='artifacts/robust_research/selected');a=p.parse_args()
    root=Path(a.model_dir);m=json.loads((root/'model_manifest.json').read_text());model=root/'model_float32.tflite'
    assert hashlib.sha256(model.read_bytes()).hexdigest()==m['models'][model.name],'Model hash differs'
    if m['frontend_id']!='robust-highband-frame-v2':raise ValueError('This CLI supports highband-frame v2 only')
    results=[];flags=[]
    for path in a.wavs:
        x,sr=sf.read(path,dtype='float32');waves,offsets=highband_frames(x,sr,m['sample_rate']);features=np.stack([logmel_window(w,m['sample_rate']) for w in waves])[...,None]
        assert list(features.shape[1:])==m['feature_shape']
        pred,_=run_tflite_inference(model,features)
        if not np.isfinite(pred).all():raise ValueError('Nonfinite output; no label returned')
        results.append(pred)
        if np.mean(np.abs(x)>=.999)>.05:flags.append('possible_clipping')
    mean=np.mean([r.mean(0) for r in results],0)
    if m['aggregation']=='vote':
        prob=np.eye(3)[np.concatenate(results).argmax(1)].mean(0)+1e-6*mean;prob/=prob.sum()
    else:prob=mean
    calibrated=softmax(np.log(np.clip(prob,1e-7,1))/m['temperature']);policy=m['empirical_oof_rejection_policy'];accepted=bool(policy and calibrated.max()>=policy['threshold'] and not flags)
    out={'predicted_label':m['class_names'][int(prob.argmax())],'probabilities':prob.tolist(),'oof_calibrated_probabilities':calibrated.tolist(),'empirical_oof_policy':'accepted_experimental' if accepted else 'uncertain','recordings':len(results),'candidate_frames':sum(map(len,results)),'confirmed_physical_taps':None,'quality_flags':flags,'target_microphone_calibrated':False,'model_sha256':m['models'][model.name]}
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
