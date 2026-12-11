"""Compare full float32, desktop int8 and canonical int8 on the frozen test.

No policy/threshold selection is performed on these test results.
"""
import hashlib
import json
from pathlib import Path
import numpy as np
import tensorflow as tf
from coco.config import PipelineConfig
from coco.datasets import discover_dataset, group_stratified_split
from coco.pipeline import _extract_split_arrays
from coco.evaluation import compute_metrics, evaluate_fruit_level

root=Path('.')
cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml')
tr,va,te=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
assert not (set(tr.coconut_id)&set(te.coconut_id) or set(va.coconut_id)&set(te.coconut_id))
_,_,x,y=_extract_split_arrays(te,cfg)
results={}; probs={}; raw={}; quantized=None
for name,path,kind in [
 ('float32','artifacts/ensemble/model_float32.tflite',tf.lite.experimental.OpResolverType.BUILTIN),
 ('desktop_int8','artifacts/ensemble/model_int8.tflite',tf.lite.experimental.OpResolverType.BUILTIN),
 ('reference_int8','artifacts/ensemble/model_int8.tflite',tf.lite.experimental.OpResolverType.BUILTIN_REF)]:
 it=tf.lite.Interpreter(model_path=path,experimental_op_resolver_type=kind,num_threads=1);it.allocate_tensors()
 inp=it.get_input_details()[0];out=it.get_output_details()[0];rows=[];rawrows=[];qs=[]
 for sample in x:
  v=sample[None].astype(inp['dtype'])
  if inp['dtype']==np.int8:
   s,z=inp['quantization'];v=np.clip(np.rint(sample[None]/s+z),-128,127).astype(np.int8);qs.append(v[0])
  it.set_tensor(inp['index'],v);it.invoke();o=it.get_tensor(out['index'])[0];rawrows.append(o.copy())
  if out['dtype']==np.int8:
   s,z=out['quantization'];o=(o.astype(np.float32)-z)*s
  rows.append(o)
 probs[name]=np.array(rows);raw[name]=np.array(rawrows)
 if qs:quantized=np.array(qs)
 results[name]={'tap':compute_metrics(y,probs[name].argmax(1),cfg.class_names()),'fruit':evaluate_fruit_level(te.coconut_id.to_numpy(),y,probs[name],cfg.class_names()),'bytes':Path(path).stat().st_size,'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest()}
print(json.dumps({k:{'tap_acc':v['tap']['accuracy'],'fruit_acc':v['fruit']['accuracy'],'bytes':v['bytes']} for k,v in results.items()},indent=2),flush=True)
report={'models':results,'records':len(y),'fruits':te.coconut_id.nunique(),'reference_vs_float_class_disagreements':int(np.sum(probs['reference_int8'].argmax(1)!=probs['float32'].argmax(1))),'reference_vs_desktop_int8_class_disagreements':int(np.sum(probs['reference_int8'].argmax(1)!=probs['desktop_int8'].argmax(1))),'reference_vs_float_max_probability_difference':float(np.abs(probs['reference_int8']-probs['float32']).max()),'note':'Previously reused test; no new independent evaluation. Thresholds were not selected here.'}
dest=Path('reports/esp32s3_buffered');dest.mkdir(parents=True,exist_ok=True)
(dest/'comparison.json').write_text(json.dumps(report,indent=2))
# Fixed full-test vectors for hardware equivalence, not for training/calibration.
p=Path('firmware/esp32s3_benchmark/full_test.h')
with p.open('w') as f:
 f.write('#pragma once\n#include <stdint.h>\nconstexpr int kFullTestCount='+str(len(y))+';\nstatic const int8_t kFullInputs[kFullTestCount][800]={\n')
 for v in quantized.reshape(-1,800):f.write('{'+','.join(map(str,v.tolist()))+'},\n')
 f.write('};\nstatic const int8_t kFullExpected[kFullTestCount][3]={\n')
 for row in raw['reference_int8']:f.write('{'+','.join(map(str,row.tolist()))+'},\n')
 f.write('};\n')
# Preserve per-fruit predictions for honest, descriptive pooling analysis.
rows=[]
for n,(_,record) in enumerate(te.iterrows()):
 rows.append({'fruit':record.coconut_id,'label':int(y[n]),'probabilities':{k:v[n].tolist() for k,v in probs.items()}})
(dest/'predictions.json').write_text(json.dumps(rows,indent=2))
