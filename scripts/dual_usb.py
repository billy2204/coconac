"""USB transport on the attached host. WSL verifies all scores separately."""
import argparse
import json
from pathlib import Path
import time
from verify_resume_hil import Client
from live_fruit import query


def capture(c, folder):
    from esptool.reset import HardReset
    features=(folder/'dual.f32').read_bytes()
    assert len(features)==30*3200
    def x(i):
        return features[i*3200:(i+1)*3200]
    def batch(indices,resume=False):
        result=[query(c,'RESUME 910' if resume else 'BEGIN 910')]
        for i,idx in enumerate(indices,start=5 if resume else 0):
            c.payload('ADD',910,x(idx),i)
            result.append(c.line())
        result.append(query(c,'PAIR_END 910'))
        return result
    runs=[]
    for i in range(3):
        c.s.setDTR(False)
        c.s.setRTS(False)
        c.s.reset_input_buffer()
        HardReset(c.s,True)()
        boot=[]
        for _ in range(40):
            line=c.line()
            boot.append(line)
            if line=='READY':
                break
        assert boot[-1]=='READY'
        time.sleep(.8)
        r=dict(boot=boot,info=query(c,'INFO'),before=query(c,'MICSTAT'),start=query(c,'PAIRSTAT'),pairs=[])
        print(i,r['start'],flush=True)
        assert 'efuse_mac_raw=c878e48fcba4' in r['info'] and 'ready=1' in r['start']
        for n in range(10*i,10*i+10):
            for parallel in (n%2,1-n%2):
                c.payload('PAIR',n,x(n),parallel)
                r['pairs'].append(c.line())
        r['five']=batch(range(5))
        r['seven']=batch(range(7))
        # Deliberately repeated inputs force disagreement for state testing only.
        r['conflict']=batch([1,2,1,2,2])
        r['resume']=batch([3,4],True)
        c.payload('PAIR',100,bytes.fromhex('0000c07f')+bytes(3196),1)
        r['nan']=c.line(allow_error=True)
        r['after']=query(c,'MICSTAT')
        r['end']=query(c,'PAIRSTAT')
        r['last']=query(c,'INFO')
        print(i,r['pairs'][0],r['pairs'][1],r['end'],flush=True)
        runs.append(r)
        (folder/'dual.json').write_text(json.dumps(runs,indent=2)+'\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',required=True)
    ap.add_argument('--folder',type=Path,required=True)
    args=ap.parse_args()
    with (args.folder/'dual.log').open('w') as log:
        client=Client(args.port,log)
        try:
            capture(client,args.folder)
        finally:
            client.s.close()
