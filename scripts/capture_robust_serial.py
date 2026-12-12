"""USB-host serial measurement only; code/build/evaluation remain Windows/WSL."""
import argparse,time,serial
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--port',default='/dev/cu.usbmodem101');p.add_argument('--output',type=Path,required=True);p.add_argument('--resets',type=int,default=3);p.add_argument('--marker',default='ROBUST_READY');a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
with serial.Serial(a.port,115200,timeout=.5) as s:
    for boot in range(1,a.resets+1):
        s.reset_input_buffer();s.dtr=False;s.rts=True;time.sleep(.1);s.rts=False;deadline=time.monotonic()+60
        with (a.output/f'boot{boot}.txt').open('w') as log:
            while time.monotonic()<deadline:
                data=s.readline()
                if not data:continue
                line=data.decode('utf-8','replace').rstrip();log.write(line+'\n');log.flush()
                if any(k in line for k in ['FAIL','Guru Meditation','Stack canary']):raise RuntimeError(line)
                if line.startswith(('ROBUST_BEGIN','MODEL_SHA256','ALLOC','ROBUST_TEST')) or a.marker in line:print('boot',boot,line,flush=True)
                if a.marker in line:break
            else:raise TimeoutError(f'Boot{boot} incomplete')
print('CAPTURE_COMPLETED',flush=True)
