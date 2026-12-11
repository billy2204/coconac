import time,serial,argparse
from pathlib import Path
ap=argparse.ArgumentParser(description='Capture physical ESP32 full-configuration serial checks on the USB host')
ap.add_argument('--port',default='/dev/cu.usbmodem101')
ap.add_argument('--output',type=Path,required=True)
args=ap.parse_args()
root=args.output;root.mkdir(parents=True,exist_ok=True)
with serial.Serial(args.port,115200,timeout=.5) as ser:
 def reset():
  ser.reset_input_buffer();ser.dtr=False;ser.rts=True;time.sleep(.1);ser.rts=False
 def collect(name,marker,timeout):
  deadline=time.monotonic()+timeout
  with (root/(name+'.txt')).open('w') as log:
   while time.monotonic()<deadline:
    data=ser.readline()
    if not data:continue
    line=data.decode('utf8','replace').rstrip();log.write(line+'\n');log.flush()
    if not line.startswith('PIPE_VECTOR'):print(name,line,flush=True)
    if line.startswith('FAIL') or 'Guru Meditation' in line or 'Stack canary' in line:raise RuntimeError(name+': '+line)
    if marker in line:return
  raise TimeoutError(name+' did not finish')
 reset();collect('boot1','READY commands=',50)
 for command,name,marker,timeout in [('M','matrix','MATRIX_DONE',80),('C','pipeline','PIPELINE_DONE',90),('S','sessions','SESSIONS_DONE',80),('F','faults','FAULTS_DONE',15),('R','before-midreset','MIDRESET pending=1',10)]:
  ser.write(command.encode());ser.flush();collect(name,marker,timeout)
 reset();collect('boot2-midreset','READY commands=',50)
 ser.write(b'T');ser.flush();collect('after-midreset','RESET_STATUS',10)
 reset();collect('boot3','READY commands=',50)
 print('CAPTURE_COMPLETED',flush=True)
