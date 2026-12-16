from pathlib import Path
import secrets,json,sys
folder=Path(sys.argv[1])
p=folder/'monitor.json'
if not p.exists():
    p.write_text(json.dumps(dict(key=secrets.token_hex(32),ap=secrets.token_hex(12))))
    p.chmod(0o600)
d=json.loads(p.read_text())
(folder/'monitor_keys.h').write_text('#pragma once\nstatic constexpr uint8_t monitorKey[32]={'+','.join(map(str,bytes.fromhex(d['key'])))+'};\nstatic constexpr char monitorPass[]="'+d["ap"]+'";\n')
