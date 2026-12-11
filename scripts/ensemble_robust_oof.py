"""Prespecified three-seed OOF sensitivity for the top two phase1 students."""
import gc,json,time,sys
import numpy as np
import tensorflow as tf
from research_robust_models import read_data,splits,fit,predict,metric,write,REP,SCRATCH,CONFIGS
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
result=json.loads((REP/'ensemble_results.json').read_text()) if (REP/'ensemble_results.json').exists() else []
for name in (sys.argv[1:] or ['cnn16_robust','cnn32_robust']):
    data=read_data('paper_development' if name.startswith('paper_') else 'development');folds=splits(data)
    configs=CONFIGS+json.loads((REP/'frame_candidate_grid.json').read_text())
    conf=next(c for c in configs if c['name']==name)
    for fold,ti,vi,oi,ov in folds:
        base=np.load(REP/f'{name}_fold{fold}.npz');epoch=json.loads((REP/f'{name}_fold{fold}.json').read_text())['epochs'];pp=[base['probabilities']];nn=[base['noisy_probabilities']]
        for seed in [17,73]:
            dest=REP/f'{name}_seed{seed}_fold{fold}.npz'
            if dest.exists():
                z=np.load(dest);pp.append(z['probabilities']);nn.append(z['noisy_probabilities']);continue
            print('ENSEMBLE_REFIT',name,fold,seed,epoch,flush=True)
            model,_,_=fit(data,oi,None,conf,seed,epochs=epoch)
            p=predict(model,data[conf['repr']][ov]);n=predict(model,data[conf['repr']+'_noise'][ov]);pp.append(p);nn.append(n)
            np.savez_compressed(dest,probabilities=p,noisy_probabilities=n)
            model.save(SCRATCH/f'{name}_seed{seed}_fold{fold}.keras');del model;gc.collect()
        p=np.mean(pp,0);n=np.mean(nn,0);clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],n)
        rec={'candidate':name+'_ensemble','fold':fold,'epochs':epoch,'seeds':[42,17,73],'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1']}
        np.savez_compressed(REP/f'{name}_ensemble_fold{fold}.npz',indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=n)
        write(f'{name}_ensemble_fold{fold}.json',rec);result=[r for r in result if not (r['candidate']==rec['candidate'] and r['fold']==fold)];result.append(rec);write('ensemble_results.json',result);print('ENSEMBLE_RESULT',json.dumps(rec),flush=True)
print('ENSEMBLE_STUDY_DONE',flush=True)
