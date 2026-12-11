"""Package the full float32 model losslessly; evaluate without fitting/tuning."""
from pathlib import Path
import hashlib,json,zlib,shutil
import numpy as np
import tensorflow as tf
from coco.config import PipelineConfig
from coco.datasets import discover_dataset,group_stratified_split
from coco.pipeline import _extract_split_arrays
from coco.evaluation import compute_metrics,evaluate_fruit_level

ROOT=Path(__file__).resolve().parents[1]

def main():
    import os
    os.chdir(ROOT)
    src=Path('artifacts/ensemble/model_float32.tflite')
    raw=src.read_bytes(); packed=zlib.compress(raw,9)
    assert zlib.decompress(packed)==raw
    out=Path('artifacts/esp32s3_float');out.mkdir(exist_ok=True)
    (out/'model_float32.tflite.zlib').write_bytes(packed)
    fw=Path('firmware/esp32s3_float');fw.mkdir(exist_ok=True)
    shutil.copyfile('firmware/esp32s3_benchmark/fruit_session.h',fw/'fruit_session.h')
    (fw/'model_blob.h').write_text('#pragma once\n#include <stddef.h>\nextern const unsigned char kModelBlob[];\nextern const unsigned int kModelBlobSize;\nconstexpr unsigned kRawModelSize='+str(len(raw))+';\nconstexpr unsigned kRawModelCrc='+str(zlib.crc32(raw))+'u;\n')
    with (fw/'model_blob.h').open('a') as f:
        f.write('constexpr char kRawModelSha256[]=\"'+hashlib.sha256(raw).hexdigest()+'\";\n')
    with (fw/'model_blob.cpp').open('w') as f:
        f.write('#include "model_blob.h"\n#ifndef COCO_MODEL_RAW\n#define COCO_MODEL_RAW 0\n#endif\n#if COCO_MODEL_RAW\n')
        for which,b in enumerate((raw,packed)):
            if which:f.write('#else\n')
            f.write('alignas(16) const unsigned char kModelBlob[] = {\n')
            for start in range(0,len(b),16):f.write(','.join(f'0x{v:02x}' for v in b[start:start+16])+',\n')
            f.write('};\nconst unsigned int kModelBlobSize=sizeof(kModelBlob);\n')
        f.write('#endif\n')
    cfg=PipelineConfig.from_yaml('artifacts/ensemble/config.yaml')
    tr,va,te=group_stratified_split(discover_dataset(cfg.paths.metadata_csv,cfg.paths.raw_dir),cfg.split)
    assert not(set(tr.coconut_id)&set(te.coconut_id) or set(va.coconut_id)&set(te.coconut_id))
    _,_,x,y=_extract_split_arrays(te,cfg)
    it=tf.lite.Interpreter(model_content=raw,experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF,num_threads=1)
    it.allocate_tensors();inp=it.get_input_details()[0];op=it.get_output_details()[0]
    assert inp['dtype']==np.float32 and op['dtype']==np.float32
    assert not any(d['dtype'] in (np.int8,np.uint8,np.int16) for d in it.get_tensor_details())
    probs=[]
    for sample in x:
        it.set_tensor(inp['index'],sample[None].astype(np.float32));it.invoke();probs.append(it.get_tensor(op['index'])[0])
    probs=np.array(probs)
    keras=tf.keras.models.load_model('artifacts/ensemble/cnn_model.keras',compile=False)
    pk=keras.predict(x,verbose=0)
    with (fw/'float_fixtures.h').open('w') as f:
        f.write('#pragma once\nconstexpr unsigned kVectorCount='+str(len(y))+';\nstatic const float kInputs[kVectorCount][800]={\n')
        for row in x.reshape(-1,800):f.write('{'+','.join(format(float(v),'.9e')+'f' for v in row)+'},\n')
        f.write('};\nstatic const float kExpected[kVectorCount][3]={\n')
        for row in probs:f.write('{'+','.join(format(float(v),'.9e')+'f' for v in row)+'},\n')
        f.write('};\n')
    summary={'raw_bytes':len(raw),'packed_bytes':len(packed),'reduction_percent':100*(1-len(packed)/len(raw)),'raw_sha256':hashlib.sha256(raw).hexdigest(),'packed_sha256':hashlib.sha256(packed).hexdigest(),'raw_crc32':zlib.crc32(raw),'lossless_roundtrip_exact':True,'keras_file_bytes':Path('artifacts/ensemble/cnn_model.keras').stat().st_size,'keras_parameter_count':keras.count_params(),'keras_tap':compute_metrics(y,pk.argmax(1),cfg.class_names()),'full_float32_tap':compute_metrics(y,probs.argmax(1),cfg.class_names()),'full_float32_fruit':evaluate_fruit_level(te.coconut_id.to_numpy(),y,probs,cfg.class_names()),'keras_vs_float32_class_disagreements':int(np.sum(pk.argmax(1)!=probs.argmax(1))),'keras_vs_float32_max_score_difference':float(np.max(np.abs(pk-probs))),'note':'Previously reused held-out test; no training/calibration/threshold selection performed. Lossless packing preserves every model byte.'}
    Path('reports/esp32s3_float/comparison.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if not isinstance(v,dict)},indent=2),flush=True)
if __name__=='__main__':main()
