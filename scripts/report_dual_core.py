"""Validate dual-core hardware logs against the two unquantized TFLite models."""
import sys
import hashlib,json,math,shutil,statistics
from pathlib import Path
import numpy as np
from verify_resume_hil import parse

C=Path('../CoCo-training-cache/dual-core')
R=Path('reports/dual_core')
A=Path('artifacts/dual_core')
app=A/'esp32s3_resume.ino.bin'
robust = '--robust' in sys.argv
ota = '--ota' in sys.argv
if robust:
    C, R = C.parent/'robust-s3', R.parent/'robust_s3'
    app = C/'final.app.bin'
if ota:
    C, R, A = C.parent/'ota', R.parent/'ota', A.parent/'ota'
    app = C/'final.app.bin'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(name):
    return json.loads((C/name).read_text())
def save(p,x):
    p.write_text(json.dumps(x,indent=2)+'\n')
def stats(values):
    v=sorted(values)
    return dict(n=len(v),median_us=statistics.median(v),p95_us=v[math.ceil(.95*len(v))-1])
def mic(run):
    a,b=parse(run['before']),parse(run['after'])
    assert a['active']==b['active']=='1' and int(b['samples'])>int(a['samples'])
    assert b['read_errors']==b['dma_overflows']=='0'
def match(v,p):
    actual=np.array([float(k) for k in v.split(',')])
    assert len(actual)==3 and np.isfinite(actual).all()
    err=float(np.max(abs(actual-p)))
    assert err<1e-4 and actual.argmax()==np.argmax(p)
    return err
def pairs(lines,mode):
    rows=[parse(line) for line in lines if parse(line)['parallel']==str(mode)]
    assert sorted(int(row['id']) for row in rows)==list(range(30))
    errors={}
    for key,name in [('a','spatial'),('b','legacy')]:
        errors[name]=max(match(r[key],ref[name][int(r['id'])]) for r in rows)
    return dict(wall=stats([int(r['wall_us']) for r in rows]),max_error=errors)
ref=json.loads(Path('reports/dual_core/reference.json').read_text()) if (ota or robust) else read('reference.json')
legacy=sha(Path('artifacts/ensemble/model_float32.tflite'))
spatial=sha(Path('artifacts/antigravity_resume/model_float32.tflite'))
runs=read('dual.json')
assert len(runs)==3
times={}
for run in runs:
    assert any(spatial in line for line in run['boot'])
    assert any('USB_UART_CHIP_RESET' in line for line in run['boot'])
    info=parse(run['info'])
    assert int(info['app_bytes'])==app.stat().st_size and info['cpu']=='240'
    mic(run)
    end=parse(run['end'])
    assert end['spatial_core']=='1' and end['legacy_core']=='0' and end['legacy_sha']==legacy
    assert end['jobs']=='39' and end['ready']=='1'
    assert run['nan']=='ERR dual_inference'
    for label,idx,new in [('five',list(range(5)),5),('seven',list(range(7)),7),
                          ('conflict',[1,2,1,2,2],5),('resume',[1,2,1,2,2,3,4],2)]:
        row=parse(run[label][-1])
        assert int(row['taps'])==len(idx) and int(row['new'])==new
        scores=np.mean([ref['spatial'][k] for k in idx],axis=0)
        match(row['p'],scores)
        different=label=='conflict'
        assert int(row['conflict'])==int(different) and int(row['class'])==(-1 if different else 0)
        times.setdefault(label,[]).append(int(row['total_us']))
allpairs=[line for r in runs for line in r['pairs']]
sequential,parallel=[pairs(allpairs,i) for i in (0,1)]
usb=read('usb.json')
expected=json.loads((C.parent/'live-taps/expected.json').read_text())
assert set(expected)==set(usb['checks'])
for k,line in usb['checks'].items():
    result=parse(line)
    assert [int(v) for v in result['onsets'].split(',') if v]==expected[k]['onsets']
    assert int(result['passed'])==expected[k]['passed']
ambient=[parse(line) for _,line in usb['commands'] if line.startswith('LIVE ')]
assert len(ambient)==2 and all(s['class']=='-1' and s['taps']=='0' for s in ambient)
if robust:
    pkg=Path("artifacts/ota/CoCo-S3-2026121503.ota.bin")
    assert pkg.read_bytes()[128:]==app.read_bytes()
    assert 'slot=app0 pending=0 active=0' in (C/'first-boot.log').read_text()
    assert (C/'app0-verify.log').read_text().count('digest matched')==2
    assert 'ERR live_state' in read('stale-before.json')[1]
    after=read('stale-after.json')
    assert 'retained_taps=0' in after[2][1] and after[3][1]=='ERR live_state'
    assert 'class=-1' in after[4][1] and 'invoke_us=0' in after[4][1]
    waiting=read('wait-after.json')
    assert waiting[2][1]=='ERR live_expired' and 'retained_taps=0' in waiting[3][1]
    for stage in ('before','after'):
        lines=read('split-'+stage+'.json')
        outputs=[parse(response) for q,response in lines if q.startswith('PAIR_END ')]
        assert [int(s['class']) for s in outputs]==([0,0] if stage=='before' else [-1,-1,0,-1,-1,-1])
        if stage=='after':
            assert [int(s['new']) for s in outputs]==[5,1,1,5,1,1]
            assert [response for q,response in lines if q.startswith('LIVE BEGIN ')]==['ERR live_command']*4
        for _,s in lines:
            if s.startswith('MICSTAT'):
                assert parse(s)['read_errors']==parse(s)['dma_overflows']=='0'
    summary=dict(release=2026121503, app_bytes=app.stat().st_size,app_sha256=sha(app),
                 package_sha256=sha(pkg),legacy_sha256=legacy,spatial_sha256=spatial,
                 resets=len(runs),sequential=sequential,parallel=parallel,read_errors=0,
                 dma_overflows=0,matched_detector_replays=len(expected),ambient_no_label=len(ambient),
                 cached_session_times={k:stats(v) for k,v in times.items()},
                 accuracy_on_physical_fruit=None)
    for name in ['dual','usb','split-before','split-after','stale-before','stale-after','wait-after']:
        shutil.copyfile(C/(name+'.json'),R/(name+'.json'))
    save(R/'summary.json',summary)
    print(json.dumps(summary,indent=2))
    sys.exit(0)

if ota:
    pkg = A/'CoCo-S3-2026121502.ota.bin'
    assert pkg.read_bytes()[128:]==app.read_bytes()
    def log(name):
        return (C/name).read_text()
    assert 'OTA HEALTH_FAILED' in log('rollback-boot.log')
    assert 'slot=app0 pending=0 active=0' in log('rollback-boot.log')
    assert 'COCO-S3-OTA:2026121502' in log('final-boot.log')
    assert 'slot=app1 pending=0 active=0' in log('final-boot.log')
    assert 'PAIR ready=1 jobs=1 spatial_core=1 legacy_core=0' in log('final-boot.log')
    assert '0x00410000' in log('verify-final.log') and 'digest matched' in log('verify-final.log')
    assert [x[1] for x in read('negative.json')]==[403,413,400,400]
    stage=read('safari.json')[0]
    assert stage['response']=='STAGED' and stage['bytes']==pkg.stat().st_size
    assert read('safari-ui-replay.json')[-1]['detail']['percent']==100
    save(A/'manifest.json',dict(release=2026121502,app_bytes=app.stat().st_size,
        app_sha256=sha(app),package=pkg.name,package_bytes=pkg.stat().st_size,
        package_sha256=sha(pkg),slot_at_verification='app1',offset_at_verification='0x410000',
        legacy_sha256=legacy,spatial_sha256=spatial,precision='float32'))
    summary=dict(resets=len(runs),sequential=sequential,parallel=parallel,
        session_times={k:stats(v) for k,v in times.items()},read_errors=0,dma_overflows=0,
        matched_detector_replays=len(expected),ambient_no_label=len(ambient),
        transfer='Safari macOS through serial HTTP relay to ESP32-S3, UI completion captured separately in replay',
        direct_wifi_tested=False,iphone_tested=False,forced_rollback=True,accuracy_on_physical_taps=None)
    save(R/'summary.json',summary)
    for name in ['dual.json','usb.json','negative.json','safari.json','safari-ui-replay.json']:
        shutil.copyfile(C/name,R/name)
    print(json.dumps(summary,indent=2))
    sys.exit(0)

matrix={}
for row in read('memory.json'):
    mic(row)
    assert spatial in row['model']
    stats_row=parse(row['stats'])
    matrix[['flash','PSRAM','internal'][row['weights']]]=dict(
        **pairs(row['pairs'],1),internal_free=int(stats_row['internal_free']),
        largest_internal_block=int(stats_row['internal_largest']),psram_free=int(stats_row['psram_free']))
flash=(C/'flash.log').read_text()
assert 'Hash of data verified.' in flash and 'a4:cb:8f:e4:78:c8' in flash.lower()
assert sha(app)==sha(Path('/mnt/c/Users/Billy/CoCo-resume/build')/app.name)
manifest=dict(app_sha256=sha(app),app_bytes=app.stat().st_size,app_offset='0x10000',
              previous_app='artifacts/live_taps/esp32s3_resume.ino.bin',
              layout='artifacts/antigravity_resume/esp32/esp32s3_resume.ino.partitions.bin',
              legacy_sha256=legacy,spatial_sha256=spatial,precision='float32',both_arenas='internal',
              weights='PSRAM',cores=dict(legacy=0,spatial=1,i2s=0),flashed=True)
save(A/'manifest.json',manifest)
summary=dict(resets=len(runs),sequential=sequential,parallel=parallel,
             wall_reduction=1-parallel['wall']['median_us']/sequential['wall']['median_us'],
             session_times={k:stats(v) for k,v in times.items()},memory=matrix,
             scope='Cached feature timings only. Repeated inputs for conflict/resume exercise state only.',
             total_timed_pairs=150,matched_detector_replays=len(expected),ambient_no_label=len(ambient),
             read_errors=0,dma_overflows=0,accuracy_on_physical_taps=None,
             pytest=(C/'pytest.log').read_text().strip().splitlines()[-1],
             hashes={p.name:sha(p) for p in sorted(C.glob('*.log')) if not p.name.startswith('.')})
for name in ['usb.json','dual.json','memory.json','reference.json']:
    shutil.copyfile(C/name,R/name)
save(R/'summary.json',summary)
print(json.dumps({k:v for k,v in summary.items() if k!='hashes'},indent=2))
