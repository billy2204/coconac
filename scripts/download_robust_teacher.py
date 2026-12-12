"""Run in the isolated Torch environment to fetch the pinned frozen teacher."""
from pathlib import Path
from huggingface_hub import snapshot_download
CACHE=Path('/home/billy/CoCo-training-cache/robust-20261212');CACHE.mkdir(parents=True,exist_ok=True)
p=snapshot_download('laion/larger_clap_general',revision='ada0c23a36c4e8582805bb38fec3905903f18b41',allow_patterns=['config.json','preprocessor_config.json','pytorch_model.bin','README.md'])
(CACHE/'clap_snapshot.txt').write_text(p)
print('SNAPSHOT',p)
