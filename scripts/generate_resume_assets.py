"""Generate lossless F32 firmware weights and sparse DSP tables."""
from pathlib import Path
import hashlib,json,sys
import numpy as np,librosa
from scipy.signal import get_window
from coco.portable_frontend import SOS
O=Path('artifacts/antigravity_resume');F=Path('firmware/esp32s3_resume');F.mkdir(exist_ok=True)
dsp_only='--dsp-only' in sys.argv
if dsp_only:
    F=Path('/home/billy/CoCo-training-cache/antigravity-resume-20261213/native_assets');F.mkdir(exist_ok=True);manifest={'candidate':json.loads(Path('reports/antigravity_resume/selection_locked.json').read_text())['selected']['candidate']};raw=bytes([0]);blob=bytes([0])
else:
    manifest=json.loads((O/'model_manifest.json').read_text());raw=(O/'model_float32.tflite').read_bytes();blob=(O/'model_float32.tflite.zlib').read_bytes()
mel=librosa.filters.mel(sr=16000,n_fft=512,n_mels=40,fmin=80,fmax=manifest['candidate']['fmax']).astype(np.float32);weights=[];bins=[];offset=[0]
for row in mel:
    ix=np.flatnonzero(row);weights.extend(row[ix]);bins.extend(ix);offset.append(len(bins))
window=np.pad(get_window('hann',400,fftbins=True).astype(np.float32),(56,56));angles=-2*np.pi*np.arange(256)/512;twiddle=np.stack([np.cos(angles),np.sin(angles)],1).astype(np.float32).ravel()
def arr(name,x,typ='float'):
    x=np.asarray(x).ravel();vals=[f'{float(v):.9e}f' if typ=='float' else str(int(v)) for v in x];return f'const {typ} {name}[{len(x)}]={{'+',\n'.join(','.join(vals[i:i+12]) for i in range(0,len(vals),12))+'};\n'
header='#pragma once\n#include <cstdint>\nnamespace coco_resume {\n'+f'constexpr unsigned kRawModelSize={len(raw)},kModelBlobSize={len(blob)};\n'+'extern const uint8_t kModelBlob[kModelBlobSize],kModelSha[32],kModelRaw[kRawModelSize];\nextern const float kWindow[512],kTwiddle[512],kSos[12];\n'+f'extern const uint16_t kMelOffsets[41],kMelBins[{len(bins)}];\nextern const float kMelWeights[{len(bins)}];\n}}\n'
(F/'assets.h').write_text(header);s='#include "assets.h"\nnamespace coco_resume {\n'
s+='alignas(16) '+arr('kModelRaw',list(raw),'uint8_t')
s+=arr('kModelBlob',list(blob),'uint8_t')+arr('kModelSha',list(hashlib.sha256(raw).digest()),'uint8_t')
for name,x in [('kWindow',window),('kTwiddle',twiddle),('kSos',SOS),('kMelWeights',weights)]:s+=arr(name,x)
s+=arr('kMelOffsets',offset,'uint16_t')+arr('kMelBins',bins,'uint16_t');(F/'assets.cpp').write_text(s+'}\n');print('ASSETS',len(raw),len(blob),len(weights))
