"""Gate distillation on development evidence; train teacher only inside each split."""
import gc,json
import numpy as np
import tensorflow as tf
from scipy.special import softmax
from research_robust_models import REP,SCRATCH,CONFIGS,read_data,splits,fit,predict,metric,write
for g in tf.config.list_physical_devices('GPU'):tf.config.experimental.set_memory_growth(g,True)
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(2)
lock=json.loads((REP/'preliminary_selection.json').read_text())
if not lock['distillation_gate']:
    write('distillation_status.json',{'performed':False,'reason':'No teacher robustness score above selected deployable student on development'});print('DISTILL_SKIPPED',flush=True);raise SystemExit(0)
name=lock['best_windows_teacher']['name'];paper=name.startswith('paper_');prefix='paper_development' if paper else 'development'
configs=CONFIGS+json.loads((REP/'frame_candidate_grid.json').read_text());teacher=next(c for c in configs if c['name']==name)
conf={'name':('paper_' if paper else '')+'cnn32_distilled','repr':'mel32','model':'cnn','robust':True,'channels':[16,24,32],'teacher_name':name,'teacher_temperature':2.0,'supervised_fraction':.5}
write('distillation_candidate_grid.json',[conf]);data=read_data(prefix);folds=splits(data);records=[]
for fold,ti,vi,oi,ov in folds:
    dest=REP/f"{conf['name']}_fold{fold}.npz"
    if dest.exists():records.append(json.loads(dest.with_suffix('.json').read_text()));continue
    tepoch=json.loads((REP/f'{name}_fold{fold}.json').read_text())['epochs']
    # Inner student's teacher must not see inner validation labels in training.
    print('DISTILL_INNER_TEACHER',fold,name,tepoch,flush=True)
    m,_,_=fit(data,ti,None,teacher,42,epochs=tepoch);soft=np.zeros((len(data['labels']),3),np.float32)
    soft[ti]=softmax(np.log(np.clip(predict(m,data[teacher['repr']][ti]),1e-7,1))/2,axis=1)
    del m;gc.collect();student,epoch,hist=fit(data,ti,vi,conf,42,soft_targets=soft)
    write(f"{conf['name']}_fold{fold}_inner_history.json",hist);del student;gc.collect()
    print('DISTILL_OUTER_TEACHER',fold,tepoch,'student_epoch',epoch,flush=True)
    m,_,_=fit(data,oi,None,teacher,42,epochs=tepoch)
    soft=np.zeros((len(data['labels']),3),np.float32);soft[oi]=softmax(np.log(np.clip(predict(m,data[teacher['repr']][oi]),1e-7,1))/2,axis=1)
    del m;gc.collect();student,_,_=fit(data,oi,None,conf,42,epochs=epoch,soft_targets=soft)
    p=predict(student,data['mel32'][ov]);n=predict(student,data['mel32_noise'][ov]);clean=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],p);noise=metric(data['labels'][ov],data['fruits'][ov],data['ridges'][ov],n)
    rec={'candidate':conf['name'],'fold':fold,'epochs':epoch,'teacher_epochs':tepoch,'clean':clean,'noise15db':noise,'robust_score':.7*clean['macro_f1']+.3*noise['macro_f1']}
    np.savez_compressed(dest,indices=ov,fruits=data['fruits'][ov],ridges=data['ridges'][ov],labels=data['labels'][ov],probabilities=p,noisy_probabilities=n)
    write(f"{conf['name']}_fold{fold}.json",rec);student.save(SCRATCH/f"{conf['name']}_fold{fold}.keras");records.append(rec);write('distillation_results.json',records);print('DISTILL_RESULT',json.dumps(rec),flush=True)
write('distillation_status.json',{'performed':True,'teacher':name,'student':conf,'historical_test_used':False})
print('DISTILL_COMPLETED',flush=True)
