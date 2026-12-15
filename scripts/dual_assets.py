"""Generate verified lossless storage for the full legacy network and reference pairs."""
from pathlib import Path
import hashlib,json,zlib
import numpy as np
import tensorflow as tf
from coco.resume_frontend import logmel

C=Path('../CoCo-training-cache/dual-core')
F=Path('firmware/esp32s3_resume')
src=Path('artifacts/ensemble/model_float32.tflite')
raw=src.read_bytes()
digest=hashlib.sha256(raw).digest()
assert digest.hex()=='44f73065c1051204211f5b8ceb00a27323da18be18eb585436cf9175f273f432'
packed=zlib.compress(raw,9)
assert zlib.decompress(packed)==raw
def arr(name,b):
    return 'constexpr uint8_t '+name+'[] = {\n'+''.join(','.join(str(i) for i in b[k:k+20])+',\n' for k in range(0,len(b),20))+'};\n'
(F/'legacy_weights.h').write_text('#pragma once\n#include <cstdint>\nnamespace dual {\n'+
    f'constexpr unsigned kBytes={len(raw)};\n'+arr('kDigest',digest)+arr('kPacked',packed)+'}\n')
print('legacy',len(raw),len(packed),flush=True)
waves=np.fromfile(C.parent/'live-taps/windows.f32','<f4').reshape(7,3200)
dev=np.load(C.parent/'antigravity-resume-20261213/development_events.npz')
# Seven distinct windows for session checks plus 23 deterministic development events.
x=np.stack([logmel(w,8000.) for w in np.concatenate([waves,dev['waves'][::41][:23]])])
assert x.shape==(30,40,20)
x.astype('<f4').tofile(C/'dual.f32')
ref={}
for name,p in [('legacy',src),('spatial',Path('artifacts/antigravity_resume/model_float32.tflite'))]:
    it=tf.lite.Interpreter(model_path=str(p),experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
    it.allocate_tensors()
    ii,oi=it.get_input_details()[0],it.get_output_details()[0]
    print(name,ii['shape'],oi['shape'],set(op['op_name'] for op in it._get_ops_details()),flush=True)
    assert list(ii['shape'])==[1,40,20,1] and list(oi['shape'])==[1,3]
    assert all(d['dtype'] not in (np.int8,np.uint8,np.int16) for d in it.get_tensor_details())
    ref[name]=[]
    for v in x:
        it.set_tensor(ii['index'],v.reshape(1,40,20,1))
        it.invoke()
        ref[name].append(it.get_tensor(oi['index'])[0].tolist())
(C/'reference.json').write_text(json.dumps(ref,indent=2)+'\n')
