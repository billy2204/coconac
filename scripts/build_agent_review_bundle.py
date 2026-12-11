"""Create and verify source/reproduction ZIPs from a Git checkout and web snapshot.

Raw data and Keras checkpoints are written only to an external reproduction ZIP,
never added to Git. Run on the Windows/WSL workstation per AGENTS.md.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import subprocess
from pathlib import Path,PurePosixPath
from zipfile import ZipFile,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
PREFIX='CoCo-agent-review/'

def sha(data:bytes)->str:
    return hashlib.sha256(data).hexdigest()

def safe(path:str)->bool:
    p=PurePosixPath(path)
    banned={'.git','.venv','node_modules','__pycache__','.pytest_cache','certs'}
    return not p.is_absolute() and '..' not in p.parts and not any(x in banned for x in p.parts) and not p.name.startswith('.env') and p.suffix not in {'.pem','.key','.pyc'}

def write_bundle(path:Path,payload:dict[str,bytes],metadata:dict)->dict:
    assert payload and all(safe(name) for name in payload)
    manifest_name=f"BUNDLE_MANIFEST.{metadata['bundle']}.json"
    snapshot_name=f"SOURCE_SNAPSHOT.{metadata['bundle']}.json"
    manifest={name:{'bytes':len(data),'sha256':sha(data)} for name,data in sorted(payload.items())}
    with ZipFile(path,'w',ZIP_DEFLATED,compresslevel=9) as archive:
        for name,data in sorted(payload.items()):archive.writestr(PREFIX+name,data)
        archive.writestr(PREFIX+manifest_name,json.dumps(manifest,indent=2,ensure_ascii=False))
        archive.writestr(PREFIX+snapshot_name,json.dumps(metadata,indent=2,ensure_ascii=False))
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        actual=set(archive.namelist())
        expected={PREFIX+n for n in payload}|{PREFIX+manifest_name,PREFIX+snapshot_name}
        assert actual==expected
        for name,entry in manifest.items():
            data=archive.read(PREFIX+name)
            assert len(data)==entry['bytes'] and sha(data)==entry['sha256'],name
    return {'file':path.name,'bytes':path.stat().st_size,'sha256':sha(path.read_bytes()),'payload_files':len(payload),'verified':True}

def main()->None:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--web-snapshot',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    tracked=set(subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().strip('\0').split('\0'))
    source={}
    for name in sorted(tracked):
        p=ROOT/name
        if p.is_file() and not p.is_symlink() and safe(name):source[name]=p.read_bytes()
    with ZipFile(args.web_snapshot) as archive:
        for info in archive.infolist():
            if info.is_dir():continue
            assert info.filename.startswith('web/') and safe(info.filename),info.filename
            assert info.filename not in source,'Tracked/untracked web collision'
            source[info.filename]=archive.read(info)
    common={'date':'2026-12-11','repository':'https://github.com/billy2204/coconac','branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'revision':revision,'runtime_revision':'3e92785578bcca115a3a940112e99996d5007048','web_origin':'Mac untracked web snapshot','web_snapshot_sha256':sha(args.web_snapshot.read_bytes()),'note':'This is a source snapshot, not a Git checkout or a preinstalled environment. See docs/agent-review/START_HERE.md.'}
    result=[write_bundle(args.output/'CoCo-codebase-plan-proposal.zip',source,dict(common,bundle='source'))]
    support={}
    for p in sorted((ROOT/'data/raw').rglob('*.wav')):support[p.relative_to(ROOT).as_posix()]=p.read_bytes()
    assert sum(n.endswith('.wav') for n in support)==381,'Unexpected canonical WAV count'
    support['data/metadata.csv']=(ROOT/'data/metadata.csv').read_bytes()
    allowed={'.keras','.h5','.pkl','.tflite','.yaml','.npz','.cc','.h'}
    for p in sorted((ROOT/'artifacts').rglob('*')):
        if not p.is_file() or p.is_symlink() or p.suffix not in allowed:continue
        name=p.relative_to(ROOT).as_posix()
        if name not in source and safe(name):support[name]=p.read_bytes()
    assert 'artifacts/ensemble/cnn_model.keras' in support
    result.append(write_bundle(args.output/'CoCo-reproduction-data-models.zip',support,dict(common,bundle='reproduction',data_origin='Caladcad public dataset imported to 381 WAV files, 127 fruits; not ESP32 microphone recordings',checkpoint_note='Ignored training/evaluation artifacts included only in this ZIP, outside Git')))
    index={'bundles':result,'extract_both_under_same_directory':True,'root_folder':PREFIX.rstrip('/'),'revision':revision}
    (args.output/'DOWNLOADS.json').write_text(json.dumps(index,indent=2,ensure_ascii=False)+'\n')
    (args.output/'SHA256SUMS.txt').write_text(''.join(f"{r['sha256']}  {r['file']}\n" for r in result))
    print(json.dumps(index,indent=2),flush=True)

if __name__=='__main__':main()
