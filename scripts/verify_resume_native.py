"""Replay all development WAV through compiled C++ detector and packed FFT."""
from pathlib import Path
import ctypes as ct,json,subprocess,os,hashlib
import numpy as np,soundfile as sf
from coco.resume_frontend import windows_from_pcm16,logmel
C=Path('/home/billy/CoCo-training-cache/antigravity-resume-20261213');R=Path('reports/antigravity_resume');F=Path('firmware/esp32s3_resume').resolve()
cpp=C/'native_bridge.cpp';cpp.write_text('''#include "frontend.h"
using namespace coco_resume;
static RawWork raw; static MelWork mel;
extern "C" unsigned process(const int16_t* pcm,unsigned n,unsigned* onsets,float* windows,float* features){unsigned count=detect(pcm,n,onsets,raw);for(unsigned i=0;i<count;++i){if(!cut(raw,n,onsets[i],windows+i*3200)||!logMel(windows+i*3200,features+i*800,mel))return 0;}return count;}
extern "C" bool bad(int kind){float x[3200]={},out[800];if(kind==0)return logMel(nullptr,out,mel);if(kind==1)return logMel(x,out,mel);x[0]=NAN;return logMel(x,out,mel);}
''');lib=C/'frontend.so';subprocess.run(['g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC','-I',str(F),'-I',os.environ.get('COCO_DSP_ASSETS',str(F)),str(cpp),str(Path(os.environ.get('COCO_DSP_ASSETS',str(F)))/'assets.cpp'),'-o',str(lib)],check=True)
a=ct.CDLL(str(lib));fp=ct.POINTER(ct.c_float);ip=ct.POINTER(ct.c_int16);up=ct.POINTER(ct.c_uint);a.process.argtypes=[ip,ct.c_uint,up,fp,fp];a.process.restype=ct.c_uint;a.bad.argtypes=[ct.c_int];a.bad.restype=ct.c_bool
manifest=json.loads((R/'development_events.json').read_text());sources=sorted(set(r['source'] for r in manifest));fmax=json.loads((R/'selection_locked.json').read_text())['selected']['candidate']['fmax'];results=[];max_window=max_feature=max_score=0;label_changes=0;failures=[];it=None
if os.environ.get('COCO_VERIFY_MODEL'):
    import tensorflow as tf
    it=tf.lite.Interpreter(model_path=os.environ['COCO_VERIFY_MODEL'],experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF);it.allocate_tensors();ii=it.get_input_details()[0]['index'];oi=it.get_output_details()[0]['index']
def scores(x):
    it.set_tensor(ii,x.reshape(1,40,20,1));it.invoke();return it.get_tensor(oi)[0].copy()
for path in sources:
    pcm,sr=sf.read(path,dtype='int16');assert sr==16000;expected,onsets=windows_from_pcm16(pcm);pos=np.zeros(4,np.uint32);windows=np.zeros((4,3200),np.float32);features=np.zeros((4,40,20),np.float32)
    n=a.process(pcm.ctypes.data_as(ip),len(pcm),pos.ctypes.data_as(up),windows.ctypes.data_as(fp),features.ctypes.data_as(fp));same=n==len(onsets) and np.array_equal(pos[:n],onsets);we=float(abs(windows[:n]-expected).max()) if n==len(onsets) else float('inf');fe=float(abs(features[:n]-np.stack([logmel(w,fmax) for w in expected])).max()) if n==len(onsets) else float('inf');max_window=max(max_window,we);max_feature=max(max_feature,fe)
    se=0
    if it is not None and same:
        for actual,w in zip(features[:n],expected):
            p=scores(actual);q=scores(logmel(w,fmax));se=max(se,float(abs(p-q).max()));label_changes+=int(p.argmax()!=q.argmax())
        max_score=max(max_score,se)
    rec={'score_max_error':se,'source':path,'events':n,'onsets_match':bool(same),'window_max_error':we,'feature_max_error':fe};results.append(rec)
    if not same or we>2e-5 or fe>1e-3 or se>1e-4:failures.append({**rec,'cpp_onsets':pos[:n].tolist(),'python_onsets':onsets.tolist()})
guards=all(not a.bad(i) for i in range(3));silent=np.zeros(48000,np.int16);pos=np.zeros(4,np.uint32);win=np.zeros(12800,np.float32);feat=np.zeros(3200,np.float32);silence=a.process(silent.ctypes.data_as(ip),len(silent),pos.ctypes.data_as(up),win.ctypes.data_as(fp),feat.ctypes.data_as(fp))==0
report={'recordings':len(sources),'events':sum(r['events'] for r in results),'model_sha256':hashlib.sha256(Path(os.environ['COCO_VERIFY_MODEL']).read_bytes()).hexdigest() if it is not None else None,'score_label_changes':label_changes,'max_score_error':max_score,'max_window_error':max_window,'max_feature_error':max_feature,'invalid_feature_inputs_rejected':guards,'silent_pcm_rejected':silence,'failures':failures,'vectors':results,'scope':'native Linux C++, not ESP32 hardware','passed':not failures and guards and silence};(R/'native_frontend_parity.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='vectors'},indent=2));assert report['passed']
