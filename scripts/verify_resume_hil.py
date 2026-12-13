"""Native Windows replay client. Never writes firmware; needs pre-flashed F32_3 board."""
import argparse,base64,gzip,json,math,struct,time,zlib
from pathlib import Path
import serial
class Client:
    def __init__(self,port,log):
        self.s=serial.Serial(port,115200,timeout=30,write_timeout=30);self.log=log
    def line(self):
        line=self.s.readline().decode('utf-8',errors='replace').strip();self.log.write(line+'\n');self.log.flush()
        if not line:raise TimeoutError('Missing response')
        if line.startswith('ERR'):raise RuntimeError(line)
        return line
    def command(self,line):self.log.write('> '+line+'\n');self.s.write((line+'\n').encode())
    def payload(self,verb,id,b,seq=None):
        prefix=f'{verb} {id}'+(' '+str(seq) if seq is not None else '')
        self.command(f'{prefix} {len(b)} {zlib.crc32(b):08x}');assert self.line()=='SEND';self.s.write(b)
    def feature(self):
        line=self.line();assert line.startswith('FEATURE '),line;meta=parse(line);n=int(meta['bytes']);assert n==3200;b=self.s.read(n);assert len(b)==n;assert zlib.crc32(b)==int(meta['crc'],16);assert self.s.read(1)==b'\n';return struct.unpack('<800f',b)
def parse(s):return dict(p.split('=',1) for p in s.split() if '=' in p)
def probabilities(s):return [float(v) for v in parse(s)['p'].split(',')]
def error(a,b):
    if len(a)!=len(b) or not all(math.isfinite(v) for v in a):raise AssertionError('Nonfinite or wrong shape')
    return max(abs(x-y) for x,y in zip(a,b))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--port',default='COM5');ap.add_argument('--fixtures',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    with gzip.open(args.fixtures,'rt') as f:data=json.load(f)
    log=(args.output/'serial.log').open('w');client=Client(args.port,log);time.sleep(2);client.s.reset_input_buffer();client.command('INFO');info=client.line();assert 'protocol=COCO_F32_3' in info and 'ready=1' in info
    rows=[];bench=[];matrix=[];sessions=[]
    for weight in range(3):
        for arena in range(2):
            client.command(f'MEM {weight} {arena}');line=client.line();assert line.startswith('MODEL '+data['model_sha256']),line;matrix.append(parse(line));ev=data['records'][0]['events'][0]
            for i in range(30):
                client.payload('FEAT',i,base64.b64decode(ev['features']));response=client.line();e=error(probabilities(response),ev['p']);assert e<=1e-4;bench.append({'weight':weight,'arena':arena,'iteration':i,'score_max_error':e,**parse(response)})
    client.command('MEM 1 1');assert client.line().startswith('MODEL '+data['model_sha256'])
    for record in data['records']:
        id=record['id']
        for ei,ev in enumerate(record['events']):
            client.payload('FEAT',id,base64.b64decode(ev['features']));response=client.line();pe=error(probabilities(response),ev['p']);assert pe<=1e-4
            client.payload('CUT',id,base64.b64decode(ev['window']));f=client.feature();response=client.line();fe=error(f,struct.unpack('<800f',base64.b64decode(ev['features'])));ce=error(probabilities(response),ev['p']);assert fe<=1e-3 and ce<=1e-4;rows.append({'record':id,'event':ei,'mode':'cut','feature_max_error':fe,'score_max_error':ce,'direct_score_max_error':pe,**parse(response)})
        client.payload('RAW',id,base64.b64decode(record['pcm']))
        for ei,ev in enumerate(record['events']):
            f=client.feature();response=client.line();meta=parse(response);assert int(meta['onset'])==ev['onset'];fe=error(f,struct.unpack('<800f',base64.b64decode(ev['features'])));pe=error(probabilities(response),ev['p']);assert fe<=1e-3 and pe<=1e-4;rows.append({'record':id,'event':ei,'mode':'raw','feature_max_error':fe,'score_max_error':pe,**meta})
        assert client.line().startswith(f'DONE id={id} events={len(record["events"])} ')
    # Three distinct source recordings per fruit. No repeating data to fabricate 5 taps.
    for fruit in sorted(set(r['fruit'] for r in data['records'])):
        records=[r for r in data['records'] if r['fruit']==fruit];assert len(records)==3;id=records[0]['id']+100;client.command(f'BEGIN_TEST {id}');assert client.line().startswith('OK BEGIN_TEST')
        for seq,r in enumerate(records):client.payload('ADD',id,base64.b64decode(r['events'][0]['features']),seq);assert client.line()=='OK ADD'
        client.command(f'END {id}');response=client.line();assert response.startswith('FRUIT ') and 'taps=3' in response;sessions.append({'fruit':fruit,'scope':'functional 3-record fixture, not 5-7 physical hand taps',**parse(response)})
    client.command('CANCEL');assert client.line()=='OK CANCEL';client.s.close();report={'status':'passed','info':info,'records':len(data['records']),'vectors':rows,'memory_matrix':matrix,'benchmarks':bench,'sessions':sessions,'reset_verification':'run this client after each of three independent resets; not performed automatically','physical_microphone_verified':False};(args.output/'results.json').write_text(json.dumps(report,indent=2)+'\n');print('HIL_PASSED',len(rows),'vectors',len(bench),'timings')
if __name__=='__main__':main()
