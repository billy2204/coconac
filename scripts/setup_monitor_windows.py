"""One-time Wi-Fi setup from an existing Windows profile. No BLE use."""
import json,os,re,sys,time,subprocess,urllib.request,tempfile
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

AP="CoCo-Mic-78C8"
def net(*args):
    return subprocess.run(["netsh","wlan",*args],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=8).stdout
def ssid():
    m=re.search(rb"^\s*SSID\s*:\s*(.+?)\s*$",net("show","interfaces"),re.M)
    return m[1].decode().strip() if m else ""
def http(path,body=None):
    req=urllib.request.Request("http://192.168.4.1:8788/"+path,data=body)
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=2).read()

def run():
    target=sys.argv[1]
    original=ssid()
    if not original or original==AP:raise RuntimeError("Missing return network")
    key=re.search(rb"^\s*Key Content\s*:\s*(.+?)\s*$",net("show","profile","name="+target,"key=clear"),re.M)
    if not key or not 8<=len(key[1].strip())<=63: raise RuntimeError("Profile unavailable")
    data=json.loads(Path("monitor.json").read_text())
    assert len(data['ap'])==24 and data['ap'].isalnum()
    plain=b"W"+bytes([len(target.encode())])+target.encode()+key[1].strip()
    iv=os.urandom(12)
    frame=iv+AESGCM(bytes.fromhex(data["key"])).encrypt(iv,plain,None)
    if "--check" in sys.argv:
        print("Return network and saved profile available");return
    if AP.encode() in net("show","profiles"): raise RuntimeError("Setup profile already exists")
    config=f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
<name>{AP}</name><SSIDConfig><SSID><name>{AP}</name></SSID></SSIDConfig>
<connectionType>ESS</connectionType><connectionMode>manual</connectionMode>
<MSM><security><authEncryption><authentication>WPA2PSK</authentication><encryption>AES</encryption>
<useOneX>false</useOneX></authEncryption><sharedKey><keyType>passPhrase</keyType>
<protected>false</protected><keyMaterial>{data["ap"]}</keyMaterial></sharedKey></security></MSM></WLANProfile>"""
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"setup.xml";p.write_text(config)
        net("add","profile","filename="+str(p),"user=current")
    try:
        print("joining setup network",flush=True)
        for i in range(27):
            if ssid()!=AP:
                if i%6==0: net("connect","name="+AP)
            else:
                try:
                    stat=json.loads(http("device"))
                    if stat["s3"]!="c878e48fcba4" or stat["release"] not in (2026121603,2026121604):raise RuntimeError("Unexpected device")
                    print(stat,flush=True)
                    if http("setup",frame)!=b"SAVED":raise RuntimeError("Provisioning failed")
                    print("Network saved",flush=True)
                    return
                except OSError:pass
            time.sleep(1)
        raise RuntimeError("Setup timeout")
    finally:
        for _ in range(5):
            if ssid()==original:break
            net("connect","name="+original);time.sleep(4)
        net("delete","profile","name="+AP)
        print("Restored",ssid()==original,flush=True)

if __name__=="__main__":
    try:run()
    except Exception as exc:
        print(type(exc).__name__,flush=True);sys.exit(1)
