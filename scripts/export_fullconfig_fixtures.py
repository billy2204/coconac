"""Export deterministic DSP tables and PCM fixtures; no training or tuning.

The input NPZ is produced by audit_fullconfig_measure.py. PCM fixture blobs stay
outside Git; only their manifest/hash and the small generated tables are committed.
"""
import json,hashlib,struct,zlib
from pathlib import Path
import numpy as np,librosa
from scipy.signal import get_window
import tensorflow as tf
ROOT=Path('/home/billy/CoCo')
def array(f,name,data,ctype='float'):
 a=np.asarray(data).reshape(-1)
 f.write(f'alignas(16) const {ctype} {name}[{len(a)}]={{\n')
 vals=[format(float(v),'.9e')+'f' for v in a] if ctype=='float' else [str(int(v)) for v in a]
 for i in range(0,len(vals),12):f.write(','.join(vals[i:i+12])+',\n')
 f.write('};\n')
def main():
 fw=ROOT/'firmware/esp32s3_full';out=Path('/mnt/c/Users/Billy/CoCo-fullconfig-artifacts')
 d=np.load('/tmp/coco-full-audit/pipeline_fixtures.npz')
 raw=(ROOT/'artifacts/ensemble/model_float32.tflite').read_bytes();packed=zlib.compress(raw,9)
 assert zlib.decompress(packed)==raw
 it=tf.lite.Interpreter(model_content=raw);it.allocate_tensors()
 assert all(x['dtype'] not in (np.int8,np.uint8,np.int16) for x in it.get_tensor_details())
 win=np.pad(get_window('hann',400,fftbins=True).astype(np.float32),(56,56))
 mel=librosa.filters.mel(sr=16000,n_fft=512,n_mels=40,fmin=80,fmax=8000).astype(np.float32)
 angles=-2*np.pi*np.arange(256)/512
 twiddle=np.stack([np.cos(angles),np.sin(angles)],axis=1).astype(np.float32)
 names={'kWindow':win,'kMel':mel,'kTwiddle':twiddle,'kSos':d['sos']}
 records=[];manifest=[]
 for i in range(len(d['pcm'])):
  n=int(d['pcm_lengths'][i]);fruit=int(str(d['test_fruits'][i]).split('-')[1]);label=int(d['test_labels'][i]);onset=int(d['portable_onsets'][i])
  body=struct.pack('<IIII',fruit,label,n,onset)+d['pcm'][i,:n].astype('<i2').tobytes()+d['cut_pcm'][i].astype('<i2').tobytes()
  for k in ('baseline_features','cut_features','portable_features','baseline_probs','cut_probs','portable_probs'):body+=d[k][i].astype('<f4').tobytes()
  records.append(body);manifest.append({'index':i,'fruit':fruit,'label':label,'pcm_samples':n,'portable_onset':onset,'sha256':hashlib.sha256(body).hexdigest()})
 start=32+4*(len(records)+1);offsets=[start]
 for b in records:offsets.append(offsets[-1]+len(b))
 blob=struct.pack('<8sIIIIII',b'COCOF01\0',1,len(records),offsets[-1],start,0,0)+struct.pack('<'+'I'*len(offsets),*offsets)+b''.join(records)
 assert len(blob)==offsets[-1] and len(blob)<0x7e0000
 (out/'fixtures.bin').write_bytes(blob)
 sha=hashlib.sha256
 header='#pragma once\n#include <stdint.h>\n'
 for name,a in names.items():header+=f'extern const float {name}[{a.size}];\n'
 header+=f'extern const unsigned char kModelRaw[{len(raw)}];\nextern const unsigned char kModelPacked[{len(packed)}];\n'
 header+=f'constexpr unsigned kModelSize={len(raw)},kPackedSize={len(packed)},kFixtureSize={len(blob)};\n'
 header+=f'constexpr char kModelSha[]="{sha(raw).hexdigest()}";\nconstexpr char kFixtureSha[]="{sha(blob).hexdigest()}";\n'
 (fw/'assets.h').write_text(header)
 with (fw/'assets.cpp').open('w') as f:
  f.write('#include "assets.h"\n')
  for name,a in names.items():array(f,name,a)
  array(f,'kModelRaw',np.frombuffer(raw,dtype=np.uint8),'unsigned char');array(f,'kModelPacked',np.frombuffer(packed,dtype=np.uint8),'unsigned char')
 report={'fixture_bytes':len(blob),'fixture_sha256':sha(blob).hexdigest(),'model_sha256':sha(raw).hexdigest(),'records':manifest,'format':'header32, offset table uint32; record header4xu32 then true-length raw int16 PCM, cut3200 int16, three40x20 float32 features, three3-score float32 vectors; all little endian'}
 (ROOT/'reports/esp32s3_fullconfig/fixture_manifest.json').write_text(json.dumps(report,indent=2))
 print('EXPORTED',len(blob),sha(blob).hexdigest(),flush=True)
if __name__=='__main__':main()
