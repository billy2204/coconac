"""Sign a CoCo ESP32-S3 application with the offline P-256 key. Use system Python on WSL."""
from pathlib import Path
import argparse, hashlib, os, struct
from cryptography.hazmat.primitives import hashes,serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec

KEY = Path.home()/'.local/share/coco/ota/signing.pem'
HEADER = Path('firmware/esp32s3_resume/ota_public.h')
MAGIC = b'COCOS3V1'

def public_header(key):
    der=key.public_key().public_bytes(ser.Encoding.DER,ser.PublicFormat.SubjectPublicKeyInfo)
    return '#pragma once\nstatic constexpr unsigned char kOtaKey[] = {'+','.join(map(str,der))+'};\n'

def sign(key,app,release):
    if not 65536<=len(app)<=4194304 or app[0]!=0xe9 or int.from_bytes(app[12:14],'little')!=9:
        raise ValueError('Expected a single ESP32-S3 app image')
    if b'COCO-S3-OTA:'+str(release).encode()+b'\0' not in app:
        raise ValueError('Wrong firmware or release number')
    if app[23]!=1 or hashlib.sha256(app[:-32]).digest()!=app[-32:]:
        raise ValueError('Image integrity check failed')
    prefix=struct.pack('<8sII32s',MAGIC,release,len(app),hashlib.sha256(app).digest())
    signature=key.sign(prefix,ec.ECDSA(hashes.SHA256()))
    key.public_key().verify(signature,prefix,ec.ECDSA(hashes.SHA256()))
    return (prefix+bytes([len(signature)])+signature).ljust(128,b'\0')+app

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--init',action='store_true')
    parser.add_argument('--app',type=Path)
    parser.add_argument('--release',type=int)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.init and not KEY.exists():
        if HEADER.exists():
            raise SystemExit('Restore the existing key. Refusing to replace the trusted public key.')
        KEY.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        key=ec.generate_private_key(ec.SECP256R1())
        with os.fdopen(os.open(KEY, os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as f:
            f.write(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.NoEncryption()))
    if KEY.stat().st_mode & 0o077:
        raise PermissionError('Expected a private key with mode 600')
    key=ser.load_pem_private_key(KEY.read_bytes(),None)
    header=public_header(key)
    if args.init and not HEADER.exists():
        HEADER.write_text(header)
    if HEADER.read_text()!=header:
        raise ValueError('Key mismatch')
    if not args.init:
        if not args.app or not args.release or not args.out:
            parser.error('Provide --app, --release and --out')
        package=sign(key,args.app.read_bytes(),args.release)
        args.out.write_bytes(package)
        print(args.release,len(package),hashlib.sha256(package).hexdigest())
if __name__=='__main__':
    main()
