"""Native Windows replay client. Never writes firmware; needs pre-flashed F32_3 board."""
import argparse,base64,gzip,json,math,struct,time,zlib
from pathlib import Path
class Client:
    def __init__(self,port,log):
        import serial
        self.s=serial.Serial(port,115200,timeout=30,write_timeout=30);self.log=log
    def line(self,allow_error=False):
        line=self.s.readline().decode('utf-8',errors='replace').strip();self.log.write(line+'\n');self.log.flush()
        if not line:raise TimeoutError('Missing response')
        if line.startswith('ERR') and not allow_error:raise RuntimeError(line)
        return line
    def command(self,line):self.log.write('> '+line+'\n');self.s.write((line+'\n').encode())
    def payload(self,verb,id,b,seq=None):
        prefix=f'{verb} {id}'+(' '+str(seq) if seq is not None else '')
        self.command(f'{prefix} {len(b)} {zlib.crc32(b):08x}');assert self.line()=='SEND';self.write_payload(b)
    def write_payload(self,b):
        # One outstanding512-byte block; ACK provides flow control without sleeps.
        for i in range(0,len(b),512):
            block=b[i:i+512];assert self.s.write(block)==len(block)
            assert self.line()==f'ACK {i+len(block)}'
    def feature(self):
        line=self.line();assert line.startswith('FEATURE '),line;meta=parse(line);n=int(meta['bytes']);assert n==3200;b=self.s.read(n);assert len(b)==n;assert zlib.crc32(b)==int(meta['crc'],16);assert self.s.read(1)==b'\n';return struct.unpack('<800f',b)
def parse(s):return dict(p.split('=',1) for p in s.split() if '=' in p)
def probabilities(s):return [float(v) for v in parse(s)['p'].split(',')]
def error(a,b):
    if len(a)!=len(b) or not all(math.isfinite(v) for v in a):raise AssertionError('Nonfinite or wrong shape')
    return max(abs(x-y) for x,y in zip(a,b))
def score_error(response,expected):
    p=probabilities(response);e=error(p,expected);assert max(range(3),key=p.__getitem__)==max(range(3),key=expected.__getitem__),response;return e
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--port',default='COM5');ap.add_argument('--fixtures',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--reset',action='store_true');ap.add_argument('--queue-before-reset',action='store_true');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    with gzip.open(args.fixtures,'rt') as f:data=json.load(f)
    log=(args.output/'serial.log').open('w');client=Client(args.port,log)
    boot=[]
    if args.queue_before_reset:
        assert args.reset;time.sleep(2);client.s.reset_input_buffer();client.command('INFO');assert 'ready=1' in client.line();client.command('BEGIN 424242');assert client.line()=='OK BEGIN';client.payload('ADD',424242,base64.b64decode(data['records'][0]['events'][0]['features']),0);assert client.line()=='OK ADD'
    if args.reset:
        from esptool.reset import HardReset
        client.s.setDTR(False);client.s.setRTS(False);client.s.reset_input_buffer();HardReset(client.s,uses_usb=True)()
        while True:
            raw=client.s.readline()
            if not raw:raise TimeoutError('No boot completion after reset')
            line=raw.decode('utf-8',errors='replace').strip()
            if not line:continue
            log.write(line+'\n');log.flush();boot.append(line)
            if line.startswith('ERR'):raise RuntimeError(line)
            if line=='READY':break
    else:time.sleep(2)
    client.s.reset_input_buffer();client.command('INFO');info=client.line();assert 'protocol=COCO_F32_3' in info and 'ready=1' in info
    if args.queue_before_reset:
        client.command('END 424242');assert client.line(allow_error=True)=='ERR finish'
    c_mic={}
    client.command('MICSTAT');c_mic['before']=parse(client.line());assert c_mic['before']['active']=='1'
    rows=[];bench=[];matrix=[];sessions=[];raw_records=[]
    for weight in range(3):
        for arena in range(2):
            client.command(f'MEM {weight} {arena}');line=client.line(allow_error=True)
            if line.startswith('ERR'):
                assert 'alloc' in line,line
                matrix.append({'weight_mode':weight,'arena_mode':arena,'status':'allocation_failed','error':line});continue
            assert line.startswith('MODEL '+data['model_sha256']),line;matrix.append({'status':'measured',**parse(line)});ev=data['records'][0]['events'][0]
            for i in range(30):
                client.payload('FEAT',i,base64.b64decode(ev['features']));response=client.line();e=score_error(response,ev['p']);assert e<=1e-4;bench.append({'weight':weight,'arena':arena,'iteration':i,'score_max_error':e,**parse(response)})
    client.command('MEM 1 1');assert client.line().startswith('MODEL '+data['model_sha256'])
    for record in data['records']:
        id=record['id']
        for ei,ev in enumerate(record['events']):
            client.payload('FEAT',id,base64.b64decode(ev['features']));response=client.line();pe=score_error(response,ev['p']);assert pe<=1e-4
            client.payload('CUT',id,base64.b64decode(ev['window']));f=client.feature();response=client.line();fe=error(f,struct.unpack('<800f',base64.b64decode(ev['features'])));ce=score_error(response,ev['p']);assert fe<=1e-3 and ce<=1e-4;rows.append({'record':id,'event':ei,'mode':'cut','feature_max_error':fe,'score_max_error':ce,'direct_score_max_error':pe,**parse(response)})
        client.payload('RAW',id,base64.b64decode(record['pcm']))
        for ei,ev in enumerate(record['events']):
            f=client.feature();response=client.line();meta=parse(response);assert int(meta['onset'])==ev['onset'];fe=error(f,struct.unpack('<800f',base64.b64decode(ev['features'])));pe=score_error(response,ev['p']);assert fe<=1e-3 and pe<=1e-4;rows.append({'record':id,'event':ei,'mode':'raw','feature_max_error':fe,'score_max_error':pe,**meta})
        done=client.line();assert done.startswith(f'DONE id={id} events={len(record["events"])} ');raw_records.append(parse(done))
    # Three distinct source recordings per fruit. No repeating data to fabricate 5 taps.
    for fruit in sorted(set(r['fruit'] for r in data['records'])):
        records=[r for r in data['records'] if r['fruit']==fruit];assert len(records)==3;id=records[0]['id']+100;client.command(f'BEGIN_TEST {id}');assert client.line().startswith('OK BEGIN_TEST')
        for seq,r in enumerate(records):client.payload('ADD',id,base64.b64decode(r['events'][0]['features']),seq);assert client.line()=='OK ADD'
        client.command(f'END {id}');response=client.line();assert response.startswith('FRUIT ') and 'taps=3' in response;sessions.append({'fruit':fruit,'scope':'functional 3-record fixture, not 5-7 physical hand taps',**parse(response)})
    client.command('CANCEL');assert client.line()=='OK CANCEL'
    fault_results=[]
    def expect(command,expected):
        client.command(command);response=client.line(allow_error=True);assert response==expected,(command,response);fault_results.append({'command':command,'response':response})
    for kind,expected in [('HASH','ERR model_hash'),('ZLIB','ERR decompress'),('ALLOC','ERR arena_alloc')]:
        expect('FAULT '+kind,expected);client.command('INFO');assert 'ready=0' in client.line();client.command('MEM 1 1');assert client.line().startswith('MODEL '+data['model_sha256'])
    for verb,b,expected in [('FEAT',struct.pack('<800f',float('nan'),*([0.]*799)),'ERR inference'),('CUT',bytes(12800),'ERR cut_signal'),('RAW',bytes(96000),'ERR no_signal')]:
        client.payload(verb,999,b);response=client.line(allow_error=True);assert response==expected;fault_results.append({'command':verb+' invalid payload','response':response})
    # CRC mismatch consumes a complete payload and leaves the protocol synchronized.
    b=bytes(3200);client.command('FEAT 999 3200 00000000');assert client.line()=='SEND';client.write_payload(b);assert client.line(allow_error=True).startswith('ERR transport_crc_or_timeout ')
    cache_timings=[];all_events=[e for r in data['records'] for e in r['events']]
    for taps in [5,7]:
        id=1000+taps;client.command(f'BEGIN {id}');assert client.line()=='OK BEGIN'
        dsp_sum=0
        for seq,e in enumerate(all_events[:taps]):
            client.payload('WAVEADD',id,base64.b64decode(e['window']),seq);queued=client.line();assert queued.startswith('QUEUED ');dsp_sum+=int(parse(queued)['dsp_us'])
        expect(f'ADD {id} {taps-1} 3200 {zlib.crc32(bytes(3200)):08x}','SEND');client.write_payload(bytes(3200));assert client.line(allow_error=True)=='ERR enqueue'
        client.command(f'END {id}');response=client.line();assert f'taps={taps}' in response;cache_timings.append({'scope':'software fixture cache/timing only; not physical hand-tap accuracy','window_dsp_sum_us':dsp_sum,'total_compute_us':dsp_sum+int(parse(response)['total_us']),**parse(response)})
        client.command('CANCEL');assert client.line()=='OK CANCEL'
    # Overflow, wrong fruit and cancellation before inference.
    client.command('BEGIN 2000');assert client.line()=='OK BEGIN'
    for seq,e in enumerate(all_events[:7]):client.payload('ADD',2000,base64.b64decode(e['features']),seq);assert client.line()=='OK ADD'
    for id,seq in [(2000,7),(2001,8)]:
        client.payload('ADD',id,base64.b64decode(all_events[0]['features']),seq);assert client.line(allow_error=True)=='ERR enqueue'
    client.command('CANCEL');assert client.line()=='OK CANCEL';expect('END 2000','ERR finish')
    client.command('MICSTAT');c_mic['after']=parse(client.line());assert int(c_mic['after']['samples'])>int(c_mic['before']['samples']);assert int(c_mic['after']['dma_overflows'])==0 and int(c_mic['after']['read_errors'])==0
    client.s.close();report={'status':'passed','info':info,'records':len(data['records']),'vectors':rows,'raw_records':raw_records,'memory_matrix':matrix,'benchmarks':bench,'sessions':sessions,'fault_results':fault_results,'cache_timings':cache_timings,'boot_log':boot,'independent_reset_performed':args.reset,'queued_session_discarded_by_hardware_reset':args.queue_before_reset,'physical_microphone_accuracy_verified':False,'continuous_i2s':c_mic};(args.output/'results.json').write_text(json.dumps(report,indent=2)+'\n');print('HIL_PASSED',len(rows),'vectors',len(bench),'timings')
if __name__=='__main__':main()
