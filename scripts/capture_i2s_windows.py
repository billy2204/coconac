"""Native Windows microphone capture and concurrent-F32-inference diagnostic."""
from pathlib import Path
import argparse,base64,gzip,hashlib,json,struct,time,wave,zlib
from verify_resume_hil import Client,parse,score_error

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',default='COM5');p.add_argument('--seconds',type=float,default=5);p.add_argument('--read-ms',type=int,default=3000);p.add_argument('--output',type=Path,required=True);p.add_argument('--fixtures',type=Path,required=True);p.add_argument('--reset',action='store_true');args=p.parse_args();assert 300<=args.read_ms<=30000 and args.seconds>=args.read_ms/1000;args.output.mkdir(parents=True,exist_ok=True)
    log=(args.output/'serial.log').open('w');c=Client(args.port,log)
    if args.reset:
        from esptool.reset import HardReset
        c.s.setDTR(False);c.s.setRTS(False);c.s.reset_input_buffer();HardReset(c.s,uses_usb=True)()
        while True:
            line=c.s.readline().decode(errors='replace').strip()
            if not line:continue
            log.write(line+'\n');log.flush()
            if line.startswith('ERR'):raise RuntimeError(line)
            if line=='READY':break
    else:time.sleep(1);c.s.reset_input_buffer()
    c.command('INFO');info=c.line();assert 'ready=1' in info and 'protocol=COCO_F32_3' in info
    c.command('MIC START');assert c.line()=='OK MIC_START';time.sleep(.7);samples=[];start=time.monotonic()
    while time.monotonic()-start<args.seconds:
        c.command('MICSTAT');samples.append({'host_seconds':time.monotonic()-start,**parse(c.line())});time.sleep(.5)
    with gzip.open(args.fixtures,'rt') as f:fixtures=json.load(f)
    ev=fixtures['records'][0]['events'][0];c.payload('FEAT',9000,base64.b64decode(ev['features']));response=c.line();assert score_error(response,ev['p'])<=1e-4
    c.command('MIC BENCH 30');bench=parse(c.line());assert int(bench['samples_after'])>int(bench['samples_before']);assert int(bench['dma_overflows_after'])==int(bench['dma_overflows_before']);assert int(bench['read_errors_after'])==int(bench['read_errors_before']);assert score_error('RESULT p='+bench['p'],ev['p'])<=1e-4
    c.command(f'MIC READ {args.read_ms}');header=c.line();assert header.startswith('AUDIO ');a=parse(header);raw=c.s.read(int(a['bytes']));assert len(raw)==int(a['bytes']) and zlib.crc32(raw)==int(a['crc'],16);assert c.s.read(1)==b'\n';done=c.line();assert done==f'AUDIO_DONE sent={len(raw)} expected={len(raw)}'
    rawfile=args.output/'capture.s32le';rawfile.write_bytes(raw);pcm24=bytearray()
    for i in range(0,len(raw),4):pcm24.extend(raw[i+1:i+4])
    wav=args.output/'capture-24bit.wav'
    with wave.open(str(wav),'wb') as w:w.setnchannels(1);w.setsampwidth(3);w.setframerate(16000);w.writeframes(pcm24)
    c.command('MICSTAT');final=parse(c.line());c.command('MIC STOP');assert c.line()=='OK MIC_STOP';c.command('INFO');assert 'ready=1' in c.line();c.s.close()
    rate=(int(bench['samples_after'])-int(bench['samples_before']))/(int(bench['wall_us'])/1e6)
    result={'status':'signal_captured_and_concurrent_model_checked_no_maturity_label','info':info,'pins':{'bclk':42,'ws':40,'din':41,'lr':'GND/left','vdd':'3.3V'},'framework':'Arduino-ESP32 3.3.10 ESP_I2S.h','I2S':'master RX Philips mono left32-bit slots @16kHz','snap':a,'periodic_stats':samples,'concurrent_inference':bench,'effective_sample_rate_during_inference':rate,'final_stats':final,'files':{p.name:{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in [rawfile,wav]},'acoustic_taps_or_label_confirmed':False,'model_precision':'float32; PCM16/24 audio formats do not quantize model'};(args.output/'results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
