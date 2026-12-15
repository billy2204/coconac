import argparse
from pathlib import Path
import json
import os
import secrets
import serial
import subprocess
import time
from http.server import BaseHTTPRequestHandler,HTTPServer

def exchange(c, path, data=None, token="", declared=None):
    method = "GET" if data is None else "POST"
    wire = f"{method} {path} HTTP/1.1\r\nHost: 192.168.4.1\r\nConnection: close\r\n"
    if data is not None:
        wire += f"Content-Type: application/octet-stream\r\nContent-Length: {declared or len(data)}\r\nX-CoCo-Session: {token}\r\n"
    blob=(wire+"\r\n").encode()+(data or b"")
    c.write(f"BRIDGE {len(blob)}\n".encode())
    ack=c.readline().strip()
    if ack!=b'SEND': raise RuntimeError(str(ack))
    for i in range(0,len(blob),1024):
        c.write(blob[i:i+1024])
        ack=c.readline().strip()
        if ack!=b'ACK': raise RuntimeError(f"relay {i} {ack!r}")
    out=bytearray()
    while True:
        line=c.readline().strip()
        if line==b'DONE':break
        if not line.startswith(b'DATA '):raise RuntimeError(str(line))
        out.extend(c.read(int(line.split()[1])))
    headers,body=bytes(out).split(b'\r\n\r\n',1)
    return int(headers.split()[1]),body

def check(c):
    status,p=exchange(c,'/')
    assert status==200 and b'XMLHttpRequest' in p
    status,s=exchange(c,'/status')
    state=json.loads(s)
    key=state.pop('token')
    print(state,flush=True)
    assert status==200 and state['release']==2026121501
    valid=Path('final.ota.bin').read_bytes()
    results=[]
    # Reject small bodies at the HTTP layer. The serial loopback sends one short frame.
    for name,token,payload,expected in [
        ('session','invalid',b'x',403),('size',key,b'x',413),
        ('bad_signature',key,valid[:55]+bytes([valid[55]^1])+valid[56:],400),
        ('bad_payload',key,valid[:-1]+bytes([valid[-1]^1]),400)]:
        st,body=exchange(c,'/update',payload[:128] if name=='bad_signature' else payload,token,len(payload))
        print(name,st,body.decode(),flush=True)
        assert st==expected
        results.append([name,st,body.decode()])
    Path('negative.json').write_text(json.dumps(results,indent=2)+'\n')

def stage(c,filename):
    token=json.loads(exchange(c,'/status')[1])['token']
    status,body=exchange(c,'/update',Path(filename).read_bytes(),token)
    assert (status,body)==(200,b'STAGED')
    print(status,body,flush=True)

# Safari loads the page served by the board. A local-only fixture selects a
# signed File and clicks the production button. Do not modify the uploader.
JS="""<script>
(async function(){
 const report=(value)=>fetch('/__result/SECRET',{method:'POST',body:JSON.stringify({agent:navigator.userAgent,detail:value})});
 try{
  const blob=await (await fetch('/__fixture/SECRET')).blob();
  const file=new File([blob],'CoCo-test.bin',{type:'application/octet-stream'});
  const transfer=new DataTransfer();
  transfer.items.add(file);
  const input=document.getElementById('file');
  const button=document.getElementById('send');
  input.files=transfer.files;input.dispatchEvent(new Event('change'));
  for(let i=0;i<100&&button.disabled;i++) await new Promise(r=>setTimeout(r,100));
  if(button.disabled)throw Error(document.getElementById('message').textContent);
  const observe=new MutationObserver(()=>{
   const msg=document.getElementById('message');
   if(msg.classList.contains('error')||button.textContent==='Đã ghi gói'){
    observe.disconnect();
    report({button:button.textContent,message:msg.textContent,percent:document.getElementById('bar').value});
    return;
   }
  });
  observe.observe(document.body,{childList:true,subtree:true,attributes:true});
  button.click();
 }catch(e){await report(String(e))}
})();
</script>"""

def safari(c):
    # Exercise Safari UI separately without reflashing a healthy device.
    # In replay mode only the HTML, file and browser are real.
    def request(path, data=None, token=""):
        if c is not None:
            return exchange(c,path,data,token)
        if path=='/':
            app=Path('final.ota.bin').read_bytes()[128:]
            start=app.index(b'<!doctype html>')
            return 200,app[start:app.index(b'</html>',start)+7]
        if path=='/status':
            return 200,json.dumps(dict(name="Replay",release=2026121501,slot="app0",max=4194304,token=secret)).encode()
        assert path=='/update' and token==secret
        return 200,b'STAGED'

    secret=secrets.token_urlsafe(24)
    log=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def answer(self,code,body,content):
            self.send_response(code)
            self.send_header("Content-Type",content)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.path=='/'+secret:
                st,body=request('/')
                tag=JS.replace('SECRET',secret).encode()
                self.answer(st,body.replace(b'</body>',tag+b'</body>'),'text/html;charset=utf-8')
            elif self.path=='/status':
                st,body=request('/status')
                self.answer(st,body,'application/json')
            elif self.path=='/__fixture/'+secret:
                self.answer(200,Path('final.ota.bin').read_bytes(),'application/octet-stream')
            else:self.send_error(404)
        def do_POST(self):
            if self.headers.get('Origin')!=root:
                self.send_error(403);return
            size=int(self.headers.get('Content-Length',0))
            if size>4200000: self.send_error(413);return
            b=self.rfile.read(size)
            if self.path=='/__result/'+secret:
                log.append(json.loads(b))
                self.answer(200,b'OK','text/plain')
                self.server.finished=True
            elif self.path=='/update' and b==Path('final.ota.bin').read_bytes():
                st,body=request('/update',b,self.headers.get("X-CoCo-Session",""))
                log.append(dict(source='replay' if c is None else 'device',status=st,bytes=size,response=body.decode()))
                print(log[-1],flush=True)
                self.answer(st,body,'text/plain')
            else:self.send_error(400)
    with HTTPServer(('127.0.0.1',0),Handler) as http:
        root=f'http://127.0.0.1:{http.server_port}'
        http.finished=False
        http.timeout=1
        subprocess.run(['open','-a','Safari',root+'/'+secret],check=True)
        until=time.monotonic()+110
        while not http.finished and time.monotonic()<until:http.handle_request()
        print(log,flush=True)
        Path('safari-ui-replay.json' if c is None else 'safari.json').write_text(json.dumps(log,indent=2)+'\n')
        assert http.finished and log[0].get('response')=='STAGED'
        assert log[-1]['detail']['button']=='Đã ghi gói' and log[-1]['detail']['percent']==100

def boot(c,name):
    time.sleep(11)
    raw=c.read(c.in_waiting).decode(errors='replace')
    for command in ('OTA INFO','INFO','PAIRSTAT','MICSTAT'):
        c.write((command+'\n').encode())
        raw+=c.readline().decode(errors='replace')
    Path(name+'-boot.log').write_text(raw)
    print(raw[-1050:])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['smoke','check','rollback','safari','replay'])
    args=parser.parse_args()
    if args.action=='replay':
        safari(None)
        raise SystemExit(0)
    with serial.Serial(os.environ['PORT'],115200,timeout=20,write_timeout=6) as c:
        time.sleep(.4);c.reset_input_buffer()
        if args.action=='smoke':
            st,b=exchange(c,'/')
            print(st,len(b),b[:22])
        if args.action=='check':check(c)
        if args.action=='rollback':
            stage(c,'rollback.ota.bin')
            boot(c,'rollback')
        if args.action=='safari':
            safari(c)
            boot(c,'final')
