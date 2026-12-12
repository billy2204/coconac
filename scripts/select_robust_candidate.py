"""Select using development OOF only; lock before any historical test call."""
from pathlib import Path
import json,re,hashlib,sys
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.metrics import f1_score,balanced_accuracy_score,confusion_matrix
from research_robust_models import REP,CONFIGS,fruit_probs

def aggregate(f,r,p,rule):
    ids,mean=fruit_probs(f,r,p)
    if rule=='ridge_mean':return ids,mean
    out=[]
    for key,mp in zip(ids,mean):
        v=np.eye(3,dtype=np.float32)[p[f==key].argmax(1)].mean(0)
        v=v+np.float32(1e-6)*mp;out.append(v/v.sum())
    return ids,np.array(out)

def scores(y,p):
    pred=p.argmax(1)
    return {'accuracy':float(np.mean(y==pred)),'macro_f1':float(f1_score(y,pred,labels=[0,1,2],average='macro',zero_division=0)),'balanced_accuracy':float(balanced_accuracy_score(y,pred)),'confusion_matrix':confusion_matrix(y,pred,labels=[0,1,2]).tolist()}

def main():
    if (REP/'historical_test_evaluation.json').exists():
        raise RuntimeError('Historical test already evaluated; selection is frozen. Use a separate experiment with a fresh confirmation protocol.')
    names=sorted({p.stem.rsplit('_fold',1)[0] for p in REP.glob('*_fold?.npz') if '_seed' not in p.name})
    ranking=[];caches={}
    for name in names:
        rows=[];full=[]
        for k in range(3):
            path=REP/f'{name}_fold{k}.npz'
            if not path.exists():break
            a=np.load(path);rows.append(a)
        if len(rows)!=3:continue
        for rule in ['ridge_mean','vote']:
            foldrows=[];ff=[];yy=[];pp=[];nn=[]
            for a in rows:
                ids,p=aggregate(a['fruits'],a['ridges'],a['probabilities'],rule);_,n=aggregate(a['fruits'],a['ridges'],a['noisy_probabilities'],rule)
                y=np.array([a['labels'][np.flatnonzero(a['fruits']==f)[0]] for f in ids]);clean=scores(y,p);noise=scores(y,n)
                foldrows.append({'clean':clean,'noise15db':noise,'score':.7*clean['macro_f1']+.3*noise['macro_f1']})
                ff.extend(ids);yy.extend(y);pp.extend(p);nn.extend(n)
            y=np.array(yy);p=np.array(pp);n=np.array(nn);fs=np.array(ff)
            assert len(set(fs))==109 and len(fs)==109
            rec={'name':name,'aggregation':rule,'mean_robust_score':float(np.mean([r['score'] for r in foldrows])),'std_robust_score':float(np.std([r['score'] for r in foldrows])),'mean_clean_f1':float(np.mean([r['clean']['macro_f1'] for r in foldrows])),'mean_noise_f1':float(np.mean([r['noise15db']['macro_f1'] for r in foldrows])),'pooled_clean':scores(y,p),'pooled_noise':scores(y,n),'folds':foldrows}
            ranking.append(rec);caches[(name,rule)]=(fs,y,p,n)
    ranking.sort(key=lambda r:-r['mean_robust_score'])
    (REP/'all_development_ranking.json').write_text(json.dumps(ranking,indent=2)+'\n')
    # Head-only CLAP requires a Windows encoder; select a separate deployable model.
    deploy=[r for r in ranking if not r['name'].startswith('clap') and 'clap' not in r['name'] and not r['name'].endswith('_rbf')]
    selected=deploy[0];teacher=next((r for r in ranking if 'clap' in r['name']),None)
    fs,y,p,n=caches[(selected['name'],selected['aggregation'])]
    # Temperature calibrated on selected OOF fruit probabilities. Selection bias remains.
    def nll(logt):
        q=softmax(np.log(np.clip(p,1e-7,1))/np.exp(logt),axis=1)
        return -np.log(np.clip(q[np.arange(len(y)),y],1e-7,1)).mean()
    opt=minimize_scalar(nll,bounds=(np.log(.3),np.log(5)),method='bounded');temp=float(np.exp(opt.x));cp=softmax(np.log(np.clip(p,1e-7,1))/temp,axis=1)
    policies=[]
    for threshold in [.5,.6,.7,.8,.9]:
        accepted=cp.max(1)>=threshold;count=int(accepted.sum());wrong=int((cp.argmax(1)[accepted]!=y[accepted]).sum())
        policies.append({'threshold':threshold,'accepted':count,'total':len(y),'coverage':count/len(y),'errors':wrong,'error_rate':wrong/count if count else None,'accepted_true_class_counts':np.bincount(y[accepted],minlength=3).tolist()})
    # This is an empirical OOF policy, never a guaranteed confidence/accuracy claim.
    eligible=[r for r in policies if r['accepted']>=30 and r['error_rate']<=.1 and min(r['accepted_true_class_counts'])>=1]
    policy=max(eligible,key=lambda r:r['accepted']) if eligible else None
    epochs=[json.loads((REP/f"{selected['name']}_fold{k}.json").read_text())['epochs'] for k in range(3)]
    lock={'selected_deployable':selected,'best_windows_teacher':teacher,'ranking_file':'all_development_ranking.json','refit_epochs':int(np.median(epochs)),'epochs_by_fold':epochs,'ensemble_seeds':[42,17,73] if selected['name'].endswith('_ensemble') else [42],'temperature':temp,'empirical_oof_rejection_policy':policy,'policy_grid':policies,'calibration_warning':'OOF used for architecture/aggregation selection and calibration; not independent confirmation. Acceptance is not a guarantee.','historical_test_opened_this_round':False,'distillation_gate':bool(teacher and teacher['mean_robust_score']>selected['mean_robust_score'])}
    np.savez_compressed(REP/'selected_oof_fruit.npz',fruits=fs,labels=y,probabilities=p,noisy_probabilities=n,calibrated_probabilities=cp)
    (REP/('preliminary_selection.json' if '--preliminary' in sys.argv else 'selection_locked.json')).write_text(json.dumps(lock,indent=2)+'\n')
    print('SELECTED',json.dumps(lock),flush=True)
if __name__=='__main__':main()
