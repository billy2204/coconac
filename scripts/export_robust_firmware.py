"""Generate lossless weights/DSP tables; raw PCM fixtures stay outside Git."""
from pathlib import Path
import json,hashlib,shutil
import numpy as np,librosa
from scipy.signal import get_window
CACHE=Path('/home/billy/CoCo-training-cache/robust-20261212');OUT=Path('artifacts/robust_research/selected');F=Path('firmware/esp32s3_robust');WIN=Path('/mnt/c/Users/Billy/CoCo-robust/esp32s3_robust')
WIN.mkdir(parents=True,exist_ok=True);m=json.loads((OUT/'model_manifest.json').read_text());
if not (CACHE/'hardware_verification.npz').exists():
    import soundfile as sf
    from coco.robust_frontend import highband_frames,logmel_window
    v=np.load(OUT/'hardware_features.npz');sources=json.loads((OUT/'hardware_source_manifest.json').read_text());pcm=[]
    for i,row in enumerate(sources):
        x,sr=sf.read(row['source'],dtype='float32');waves,off=highband_frames(x,sr);w=waves[0];np.testing.assert_array_equal(logmel_window(w),v['inputs'][i,...,0]);pcm.append(w)
    np.savez_compressed(CACHE/'hardware_verification.npz',pcm_windows=np.array(pcm),**{k:v[k] for k in v.files})
a=np.load(CACHE/'hardware_verification.npz');assert a['inputs'].shape==(54,64,10,1)
b=(OUT/'model_float32.tflite.zlib').read_bytes();raw=(OUT/'model_float32.tflite').read_bytes();assert hashlib.sha256(raw).hexdigest()==m['models']['model_float32.tflite']
window=np.pad(get_window('hann',800,fftbins=True).astype(np.float32),(112,112));mel=librosa.filters.mel(sr=32000,n_fft=1024,n_mels=64,fmin=80,fmax=15000).astype(np.float32).ravel();angles=-2*np.pi*np.arange(512)/1024;twiddle=np.stack([np.cos(angles),np.sin(angles)],1).astype(np.float32).ravel()
header='#pragma once\n#include <cstdint>\nnamespace coco_robust {\n'+f'constexpr unsigned kRawModelSize={len(raw)},kModelBlobSize={len(b)};\n'+'extern const uint8_t kModelBlob[kModelBlobSize],kModelSha[32];\nextern const float kWindow[1024],kMel[32832],kTwiddle[1024];\n}\n'
(F/'assets.h').write_text(header)
def floats(name,x):
    v=np.asarray(x,np.float32);flat=v.ravel();body=',\n'.join(','.join(f'{z:.9e}f' for z in flat[i:i+8]) for i in range(0,len(flat),8));dims=''.join(f'[{n}]' for n in v.shape)
    return f'const float {name}{dims}={{\n{body}\n}};\n'
body='#include "assets.h"\nnamespace coco_robust {\n'
body+='alignas(16) const uint8_t kModelBlob[kModelBlobSize]={'+','.join(f'0x{x:02x}' for x in b)+'};\n'
body+='const uint8_t kModelSha[32]={'+','.join(f'0x{x:02x}' for x in hashlib.sha256(raw).digest())+'};\n'
for name,x in [('kWindow',window),('kMel',mel),('kTwiddle',twiddle)]:body+=floats(name,x)
(F/'assets.cpp').write_text(body+'}\n')
for p in F.iterdir():
    if p.is_file():shutil.copy2(p,WIN/p.name)
fixture='#pragma once\nnamespace coco_robust {\nconstexpr unsigned kCount=54;\n'
for name,key in [('kPcm','pcm_windows'),('kFeatures','inputs'),('kScores','probabilities')]:
    x=a[key];x=x.reshape((54,-1));fixture+=floats(name,x)
(WIN/'verification_fixture.h').write_text(fixture+'}\n')
with open(CACHE/'native_dsp_vectors.bin','wb') as f:
    f.write(np.uint32(54).tobytes())
    for pcm,feat in zip(a['pcm_windows'],a['inputs']):f.write(pcm.astype('<f4').tobytes());f.write(feat.astype('<f4').tobytes())
print('GENERATED',len(raw),len(b),'fixture_cpp_bytes',len(fixture.encode()),'scratch',WIN,flush=True)
