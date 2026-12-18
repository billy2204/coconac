"""Install the BLE-only CoCoNac inbox in this Mac user's launchd session."""
import argparse
import os
import plistlib
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

LABEL='vn.coconac.ble-ota'
ROOT=Path.home()/'Library/Application Support/CoCoNac/BLE-OTA'
PLIST=Path.home()/'Library/LaunchAgents'/(LABEL+'.plist')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--peripheral',type=uuid.UUID,required=True)
    parser.add_argument('--mac',required=True)
    args=parser.parse_args()
    if sys.platform!='darwin' or len(bytes.fromhex(args.mac.replace(':','')))!=6:
        parser.error('Expected macOS and a six-byte base MAC')
    import bleak
    import cryptography
    os.umask(0o077)
    source=Path(__file__).resolve().parents[1]
    for folder in ['scripts','firmware/esp32s3_resume','Inbox','verified']:
        (ROOT/folder).mkdir(parents=True,exist_ok=True)
    for name in ('scripts/ble_update.py','firmware/esp32s3_resume/ota_public.h'):
        shutil.copyfile(source/name,ROOT/name)
    options=dict(Label=LABEL,RunAtLoad=True,StartInterval=120,
                 WatchPaths=[str(ROOT/'Inbox')],ThrottleInterval=12,
                 ProgramArguments=[sys.executable,'-u',str(ROOT/'scripts/ble_update.py'),
                                   '--mac',args.mac,'--peripheral',str(args.peripheral).upper(),
                                   '--inbox',str(ROOT/'Inbox')],
                 StandardOutPath=str(ROOT/'update.log'),StandardErrorPath=str(ROOT/'update.log'))
    PLIST.parent.mkdir(parents=True,exist_ok=True)
    PLIST.write_bytes(plistlib.dumps(options))
    domain=f'gui/{os.getuid()}'
    subprocess.run(['launchctl','bootout',domain+'/'+LABEL],capture_output=True)
    subprocess.run(['launchctl','bootstrap',domain,str(PLIST)],check=True)
    print(ROOT/'Inbox')


if __name__=='__main__':
    main()
