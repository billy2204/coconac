"""Download a pinned, group-disjoint ESC50 noise subset; no maturity labels added."""
import csv,hashlib,io,json,urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
REV='33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6'
BASE=f'https://raw.githubusercontent.com/karolpiczak/ESC-50/{REV}/'
ROOT=Path('data/external/robust_noise');ROOT.mkdir(parents=True,exist_ok=True)
CATS={'rain','wind','chirping_birds','insects','vacuum_cleaner','engine','washing_machine','water_drops'}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CoCoResearch/1.0'}),timeout=60).read()
metadata=get(BASE+'meta/esc50.csv');(ROOT/'esc50.csv').write_bytes(metadata)
rows=[r for r in csv.DictReader(io.StringIO(metadata.decode())) if r['category'] in CATS]
# Include all available takes; upstream splits group takes by original source recording.
assert not ({r['src_file'] for r in rows if int(r['fold'])<5}&{r['src_file'] for r in rows if int(r['fold'])==5})
def fetch(r):
    path=ROOT/r['filename'];url=BASE+'audio/'+r['filename']
    if not path.exists():path.write_bytes(get(url))
    return {**r,'path':str(path),'url':url,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'role':'stress_only' if int(r['fold'])==5 else 'training_noise'}
with ThreadPoolExecutor(6) as pool:out=list(pool.map(fetch,rows))
(ROOT/'LICENSE').write_bytes(get(BASE+'LICENSE'))
Path('reports/robust_research/noise_provenance.json').write_text(json.dumps({'repo':'https://github.com/karolpiczak/ESC-50','revision':REV,'categories':sorted(CATS),'recordings':out},indent=2)+'\n')
print('NOISE',len(out),'train',sum(r['role']=='training_noise' for r in out),'stress',sum(r['role']=='stress_only' for r in out),flush=True)
