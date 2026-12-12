"""Reproduce hardware summary from tracked raw final-boot logs, not synthetic timing."""
from pathlib import Path
import json,re
import numpy as np
R=Path('reports/robust_research');H=R/'hardware';rows=[];vectors=[];arenas=[]
for boot in range(1,4):
    text=(H/'device-final'/f'boot{boot}.txt').read_text()
    assert 'ROBUST_READY' in text and 'bf0aadc4efa6ff1d9eb72d292c629237e4e8ba63399bbd04fdb1f7b44194e743 match=1' in text
    assert 'FAULTS no_signal_rejected=1 nan_rejected=1 null_rejected=1' in text
    for line in text.splitlines():
        if not line.startswith(('ROBUST_TEST','ALLOC','VECTOR')):continue
        pairs=dict(re.findall(r'([A-Za-z0-9_]+)=([0-9.eE+-]+)',line));p={k:float(v) if '.' in v or 'e' in v.lower() else int(v) for k,v in pairs.items()}
        if line.startswith('ROBUST_TEST'):rows.append(p)
        elif line.startswith('ALLOC'):arenas.append(p)
        else:vectors.append({'boot':boot,**p})
assert len(vectors)==162
for x in rows:assert x['n']==54 and x['failures']==x['class_failures']==0 and x['max_score_error']<1e-4
text=(H/'restored-baseline-final'/'boot1.txt').read_text();assert '44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432' in text and 'READY commands=' in text
assert 'Hash of data verified' in (H/'restore-final.txt').read_text()
h={'boots':3,'frames_per_boot':54,'numerical_failures':0,'class_failures':0,'max_feature_error':max(x['max_feature_error'] for x in rows),'max_score_error':max(x['max_score_error'] for x in rows),'arena_used':arenas[0]['arena_used'],'arena_reserve':arenas[0]['arena_reserve'],'free_internal':min(x['free_internal'] for x in rows),'free_psram':min(x['free_psram'] for x in rows),'stack_free':min(x['stack_free'] for x in rows),'dsp_median_us':float(np.median([x['dsp_us'] for x in vectors])),'invoke_median_us':float(np.median([x['invoke_us'] for x in vectors])),'invoke_p95_us':float(np.percentile([x['invoke_us'] for x in vectors],95)),'fault_guards_on_chip_passed':['silence','NaN','null'],'current_board':'baseline_fullconfig_restored','current_model_sha256':'44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432','restore_flash_hash_verified':True,'only_cut_PCM_to_logmel_and_model_on_chip':True,'new_raw_capture_detector_highpass_not_ported':True,'per_boot':rows}
(R/'hardware_summary.json').write_text(json.dumps(h,indent=2)+'\n')
print('HARDWARE_SUMMARY_VERIFIED')
