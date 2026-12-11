from zipfile import ZipFile
from xml.etree.ElementTree import iterparse
from pathlib import Path
import json,time,hashlib
p=Path('/mnt/c/Users/Billy/CoCo-source-audit.xlsx');out=Path('/tmp/coco-full-audit')
ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}';start=time.time();results=[]
with ZipFile(p) as z:
 strings=[]
 if 'xl/sharedStrings.xml' in z.namelist():
  for _,e in iterparse(z.open('xl/sharedStrings.xml'),events=('end',)):
   if e.tag==ns+'si':strings.append(''.join(t.text or '' for t in e.iter(ns+'t')));e.clear()
 for name in sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')):
  headers={};counts={};non_numeric={};maxrow=0;values={}
  for _,e in iterparse(z.open(name),events=('end',)):
   if e.tag==ns+'c':
    ref=e.attrib.get('r','');col=''.join(v for v in ref if v.isalpha());row=int(''.join(v for v in ref if v.isdigit()) or 0);maxrow=max(maxrow,row)
    v=e.find(ns+'v');txt=(v.text or '') if v is not None else ''
    if row==1:
     if e.attrib.get('t')=='s' and txt.isdigit():txt=strings[int(txt)]
     if e.attrib.get('t')=='inlineStr':txt=''.join(v.text or '' for v in e.iter(ns+'t'))
     headers[col]=txt
    elif txt:
     try:
      val=float(txt);counts[col]=counts.get(col,0)+1
      if col==list(headers)[0]:values.setdefault(col,[]).append(val)
     except ValueError:non_numeric[col]=non_numeric.get(col,0)+1
    e.clear()
   elif e.tag==ns+'row':e.clear()
  r={'sheet':name,'max_row':maxrow,'headers':headers,'numeric_sample_counts':counts,'non_numeric':non_numeric,'first_column_first_values':next(iter(values.values()),[])[:8]};results.append(r)
  print(name,'columns',len(headers),'rows',maxrow,'count_distribution',sorted(set(counts.values())),flush=True)
report={'xlsx_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'xlsx_bytes':p.stat().st_size,'sheets':results,'elapsed_seconds':time.time()-start}
(out/'xlsx_audit.json').write_text(json.dumps(report,indent=2));print('DONE',report['elapsed_seconds'],flush=True)
