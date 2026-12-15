"""WSL orchestrator: enforce current full backup and identity before authorized flash."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess
R=Path('reports/antigravity_resume');C=Path('/home/billy/CoCo-training-cache/antigravity-resume-20261213');B=Path('/mnt/c/Users/Billy/CoCo-resume/build')
def ps(command,name):
    command="$ProgressPreference='SilentlyContinue'; Set-Location $env:USERPROFILE; "+command
    r=subprocess.run(['powershell.exe','-NoProfile','-EncodedCommand',base64.b64encode(command.encode('utf-16le')).decode()],capture_output=True,text=True,stdin=subprocess.DEVNULL)
    text=r.stdout+r.stderr;(C/name).write_text(text);print(text[-4500:]);assert r.returncode==0,(name,r.returncode);return text
backup=json.loads((R/'hardware_backup_20261214.json').read_text());p=Path('/mnt/c/Users/Billy/CoCo-hardware-backups/esp32s3-com5-before-resume-20261214.bin');assert p.stat().st_size==16777216 and hashlib.sha256(p.read_bytes()).hexdigest()==backup['sha256']
app=B/'esp32s3_resume.ino.bin';assert 1024<app.stat().st_size<4194304
pb=(B/'esp32s3_resume.ino.partitions.bin').read_bytes();entries=[]
for i in range(0,len(pb),32):
    if pb[i:i+2]!=b'\xaaP':break
    _,typ,sub,offset,size,label,flags=struct.unpack('<HBBII16sI',pb[i:i+32]);entries.append((label.split(b'\0')[0].decode(),offset,size))
assert ('app0',65536,4194304) in entries and ('app1',4259840,4194304) in entries and max(o+s for _,o,s in entries)==16777216
exe="& 'C:\\Users\\Billy\\AppData\\Local\\Programs\\Python\\Python310\\Scripts\\esptool.exe' --chip esp32s3 --port COM5 --baud 460800 "
probe=ps(exe+'flash-id','pre-flash-identity-20261214.log');assert 'a4:cb:8f:e4:78:c8' in probe.lower() and ('16MB' in probe or '16 MB' in probe)
base='C:\\Users\\Billy\\CoCo-resume\\build\\'
command=exe+'write-flash --flash-mode dio --flash-freq 80m --flash-size 16MB '
for offset,name in [('0x0','esp32s3_resume.ino.bootloader.bin'),('0x8000','esp32s3_resume.ino.partitions.bin'),('0xe000','boot_app0.bin'),('0x10000','esp32s3_resume.ino.bin')]:command+=offset+" '"+base+name+"' "
log=ps(command,'flash-float32-20261214.log');assert log.count('Hash of data verified.')==4
record={'flashed':True,'port':'COM5','expected_mac':'a4:cb:8f:e4:78:c8','backup_sha256':backup['sha256'],'app_bytes':app.stat().st_size,'app_sha256':hashlib.sha256(app.read_bytes()).hexdigest(),'partitions':entries,'flash_log_sha256':hashlib.sha256((C/'flash-float32-20261214.log').read_bytes()).hexdigest(),'configured_FlashMode':'qio (Arduino bootloader upload uses dio header per generated flash_args)','next':'runtime identity, numeric parity, three resets; not yet verified'};(R/'flash_20261214.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
