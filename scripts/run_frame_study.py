"""Finite highband100ms study, same inner/outer fruit folds; no test access."""
import gc,json,time
import numpy as np
import tensorflow as tf
from research_robust_models import read_data,splits,fit,predict,metric,write,REP,SCRATCH
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
data=read_data('paper_development');folds=splits(data)
configs=[{'name':'paper_clap_linear','repr':'clap','model':'linear','C':1.0},
 {'name':'paper_clap_focal','repr':'clap','model':'mlp','hidden':[256,128,64],'focal':True,'batchnorm':True,'dropouts':[.4,.3,.2]},
 {'name':'paper_cnn32_robust','repr':'mel32','model':'cnn','robust':True,'channels':[16,24,32]}]
write('frame_candidate_grid.json',configs);results=[]
for conf in configs:
    for fold,ti,vi,oi,ov in folds:
        dest=REP/f"{conf['name']}_fold{fold}.npz"
        if dest.exists():results.append(json.loads(dest.with_suffix('.json').read_text()));continue
        start=time.time();print('FRAME_INNER',conf['name'],fold,len(ti),len(vi),flush=True)
        model,epoch,hist=fit(data,ti,vi,conf,42);write(f"{conf['name']}_fold{fold}_inner_history.json",hist)
        del model;gc.collect();print('FRAME_REFIT',conf['name'],fold,epoch,flush=True)
        model,_,_=fit(data,oi,None,conf,42,epochs=epoch)
        p=predict(model,data[conf['repr']][ov]);pn=predict(model,data[conf['repr']+'_noise'][ov])
        clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],pn)
        rec={'candidate':conf['name'],'fold':fold,'epochs':epoch,'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1'],'seconds':time.time()-start}
        np.savez_compressed(dest,indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=pn)
        write(f"{conf['name']}_fold{fold}.json",rec);results.append(rec);write('frame_results.json',results)
        if not isinstance(model,tuple):model.save(SCRATCH/f"{conf['name']}_fold{fold}.keras")
        del model;gc.collect();print('FRAME_RESULT',json.dumps(rec),flush=True)
print('FRAME_STUDY_DONE',flush=True)
