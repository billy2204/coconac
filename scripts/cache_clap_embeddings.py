"""Frozen audio-only CLAP embeddings. Run in isolated Torch env, not the TF env."""
from pathlib import Path
import json,hashlib,time,sys
import numpy as np
import torch
from transformers import ClapAudioModelWithProjection,ClapFeatureExtractor
CACHE=Path('/home/billy/CoCo-training-cache/robust-20261212');REP=Path('reports/robust_research')
split=sys.argv[1] if len(sys.argv)>1 else 'development'
assert torch.cuda.is_available()
torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
torch.manual_seed(42);np.random.seed(42)
snapshot=CACHE.joinpath('clap_snapshot.txt').read_text().strip()
processor=ClapFeatureExtractor.from_pretrained(snapshot,local_files_only=True)
model=ClapAudioModelWithProjection.from_pretrained(snapshot,local_files_only=True,torch_dtype=torch.float32,use_safetensors=False).eval().to('cuda')
for p in model.parameters():p.requires_grad_(False)
print('MODEL_READY',sum(p.numel() for p in model.parameters()),flush=True)
a=np.load(CACHE/f'{split}_events.npz');start=time.time()
for name,key in [('clean','waves48'),('noise','noisy48')]:
    path=CACHE/f'{split}_clap_{name}.npy'
    if path.exists():continue
    waves=a[key];out=[]
    for i in range(0,len(waves),4):
        inputs=processor([w for w in waves[i:i+4]],sampling_rate=48000,padding='pad',return_tensors='pt')
        inputs={k:v.to('cuda') for k,v in inputs.items()}
        with torch.inference_mode():
            y=model(**inputs).audio_embeds
            y=torch.nn.functional.normalize(y,dim=-1)
        out.extend(y.cpu().float().numpy())
        if i%100==0:print('EMBED',split,name,i,'/',len(waves),'seconds',round(time.time()-start,1),flush=True)
    out=np.array(out,np.float32);assert out.shape==(len(waves),512) and np.isfinite(out).all()
    np.save(path,out);print('CACHE_DONE',split,name,out.shape,flush=True)
record={'repository':'laion/larger_clap_general','revision':'ada0c23a36c4e8582805bb38fec3905903f18b41','model_sha256':hashlib.sha256(Path(snapshot,'pytorch_model.bin').read_bytes()).hexdigest(),'audio_parameters':sum(p.numel() for p in model.parameters()),'dtype':'float32','torch':torch.__version__,'gpu':torch.cuda.get_device_name(0),'batch_size':4,'padding':'pad','seconds':time.time()-start,'events':len(a['labels']),'split':split,'no_trainable_encoder':True}
(REP/f'{split}_clap_provenance.json').write_text(json.dumps(record,indent=2)+'\n')
