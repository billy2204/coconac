"""Export seven distinct development windows for serial timing, no fruit labels."""
from collections import defaultdict
import json
from pathlib import Path
import numpy as np
import soundfile as sf
import tensorflow as tf
from coco.resume_frontend import windows_from_pcm16, logmel

root = Path("/home/billy/CoCo-training-cache/live-taps")
data = json.loads(Path("reports/live_taps/development.json").read_text())
rows = defaultdict(list)
for path, r in data["recordings"].items():
    if not r["onsets"] or len(r["onsets"])!=r["passed"]:
        continue
    fruit = Path(path).parent.name
    x,rate = sf.read(path,dtype="int16")
    windows, onsets = windows_from_pcm16(x)
    for w,o in zip(windows,onsets):
        if int(o) in r["onsets"]:
            rows[fruit].append((path,int(o),w))
    if len(rows[fruit])>=7:
        break
chosen = rows[fruit][:7]
assert len({w.tobytes() for p,o,w in chosen}) == 7
np.array([w for p,o,w in chosen],dtype="<f4").tofile(root/"windows.f32")
net = tf.lite.Interpreter(model_path="artifacts/antigravity_resume/model_float32.tflite",
                          experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
net.allocate_tensors()
audit = []
for p,o,w in chosen:
    net.set_tensor(net.get_input_details()[0]["index"],logmel(w,8000.).reshape(1,40,20,1))
    net.invoke()
    audit.append(dict(source=p,onset=o,score=net.get_tensor(net.get_output_details()[0]["index"])[0].tolist()))
(root/"windows.json").write_text(json.dumps(audit,indent=2)+"\n")
print(fruit,len(audit))
