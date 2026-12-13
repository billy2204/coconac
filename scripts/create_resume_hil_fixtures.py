"""Prepare public historical PCM replay for native Windows serial client; outside Git."""
from pathlib import Path
import base64,gzip,hashlib,json
import numpy as np,soundfile as sf
C=Path('/home/billy/CoCo-training-cache/antigravity-resume-20261213');R=Path('reports/antigravity_resume');W=Path('/mnt/c/Users/Billy/CoCo-resume');W.mkdir(exist_ok=True)
a=np.load(C/'historical_verification.npz');events=json.loads((R/'historical_test_events.json').read_text());manifest=json.loads(Path('artifacts/antigravity_resume/model_manifest.json').read_text())
def enc(x,dtype):return base64.b64encode(np.asarray(x,dtype=dtype).tobytes()).decode()
records=[]
for src in sorted(set(r['source'] for r in events)):
    ix=[i for i,r in enumerate(events) if r['source']==src];pcm,sr=sf.read(src,dtype='int16');assert sr==16000
    records.append({'id':len(records),'source':src,'source_sha256':hashlib.sha256(Path(src).read_bytes()).hexdigest(),'fruit':events[ix[0]]['fruit'],'label':events[ix[0]]['label'],'pcm':enc(pcm,'<i2'),'events':[{'onset':events[i]['onset'],'window':enc(a['windows'][i],'<f4'),'features':enc(a['inputs'][i],'<f4'),'p':a['probabilities'][i].tolist()} for i in ix]})
payload={'model_sha256':manifest['model_sha256'],'frontend':'causal-multi-event-v3','records':records};path=W/'hil_fixtures.json.gz'
with gzip.open(path,'wt') as f:json.dump(payload,f,separators=(',',':'))
(R/'hil_fixture_manifest.json').write_text(json.dumps({'path':str(path),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'recordings':len(records),'events':sum(len(r['events']) for r in records),'purpose':'fixture parity, not new target microphone accuracy'},indent=2)+'\n');print(path)
