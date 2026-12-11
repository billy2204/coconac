"""Validate raw logs and summarize the full-configuration experiment, without tuning."""
from pathlib import Path
import hashlib,json,re

REPORT=Path(__file__).resolve().parents[1]/'reports/esp32s3_fullconfig'
def parse(line):
    out={}
    for key,value in re.findall(r'(\w+)=([^\s]+)',line):
        try:out[key]=int(value)
        except ValueError:
            try:out[key]=float(value)
            except ValueError:out[key]=value
    return out

def main():
    r=REPORT
    matrix=[parse(s) for s in (r/'matrix.txt').read_text().splitlines() if s.startswith('MATRIX model=')]
    pipeline=[parse(s) for s in (r/'pipeline.txt').read_text().splitlines() if s.startswith('PIPE_SUMMARY')]
    sessions=[parse(s) for s in (r/'sessions.txt').read_text().splitlines() if s.startswith('FRUIT_SESSION')]
    workload=[parse(s) for s in (r/'sessions.txt').read_text().splitlines() if s.startswith('WORKLOAD')]
    boots=[]
    for name in ('boot1.txt','boot2-midreset.txt','boot3.txt'):
        lines=(r/name).read_text().splitlines()
        config=parse(next(s for s in lines if s.startswith('FULL_BOOT')))
        result=parse(next(s for s in lines if s.startswith('BASELINE ')))
        assert config['mac']=='a4:cb:8f:e4:78:c8'
        assert config['flash']==16777216 and config['psram']==8388608 and config['cpu']==240
        assert config['app_partition']==4194304
        assert result['failures']==result['class_changes']==0 and result['max_score_error']<=1e-4
        boots.append({'log':name,'configuration':config,'baseline':result})
    assert len(matrix)==6 and all(x['n']==30 and x['failures']==0 for x in matrix)
    assert len(pipeline)==2 and all(x['failures']==x['pc_class_changes']==0 for x in pipeline)
    assert len(sessions)==18 and all(x['distinct_recordings']==x['processed']==3 and x['min_taps']==3 for x in sessions)
    assert len(workload)==2 and all(x['ok']==1 and x['mixed_fruits']==1 and x['label_emitted']==0 and abs(x['aggregate_checksum']-1)<1e-4 for x in workload)
    accepted=[x for x in sessions if x['accepted']]
    wrong=[x for x in accepted if x['class']!=x['label']]
    incorrect=0
    for item in sessions:
        scores=list(map(float,item['score'].split(',')))
        incorrect+=max(range(3),key=lambda c:scores[c])!=item['label']
    faults=parse(next(s for s in (r/'faults.txt').read_text().splitlines() if s.startswith('FAULTS ')))
    for key in ('hash_rejected','decompress_rejected','allocation_injection_rejected','queue_fill_ok','overflow_rejected','nonfinite_rejected'):assert faults[key]==1
    assert faults['label_after_failure']==0
    reset=parse(next(s for s in (r/'after-midreset.txt').read_text().splitlines() if s.startswith('RESET_STATUS ')))
    assert reset['pending']==reset['count']==reset['label_emitted']==0
    result={'boots':boots,'matrix':matrix,'pipeline':pipeline,'sessions':sessions,'workloads':workload,'accepted_count':len(accepted),'accepted_wrong_count':len(wrong),'accepted_wrong_fruits':[x['fruit'] for x in wrong],'rejected_count':18-len(accepted),'portable_fruit_argmax_correct':18-incorrect,'faults':faults,'reset_status':reset}
    (r/'device-results.json').write_text(json.dumps(result,indent=2))
    (r/'checks-passed.txt').write_text('Three boots, six memory placements, both DSP stages, 18 three-recording sessions, unique-record 5/7 timing workloads, fault injections and mid-session reset validated from raw logs.\n')
    print(json.dumps({k:result[k] for k in ('accepted_count','accepted_wrong_count','accepted_wrong_fruits','portable_fruit_argmax_correct')},indent=2))
if __name__=='__main__':main()
