"""Measure the three Spatial8k weight placements with both internal arenas."""
import argparse
from pathlib import Path
import json
from verify_resume_hil import Client
from live_fruit import check_device,query


def capture(c,folder):
    features=(folder/"dual.f32").read_bytes()
    assert len(features)==96000 and 'efuse_mac_raw=c878e48fcba4' in check_device(c)
    states=[]
    try:
        for wm in (2,0,1):
            c.command(f'MEM {wm} 0')
            state=dict(weights=wm,model=c.line(allow_error=True),pairs=[])
            states.append(state)
            print(state['model'],flush=True)
            if state['model'].startswith('ERR'):
                continue
            state['before']=query(c,'MICSTAT')
            for i in range(30):
                c.payload("PAIR",i,features[i*3200:(i+1)*3200],1)
                state['pairs'].append(c.line())
            state['after']=query(c,'MICSTAT')
            state['stats']=query(c,'PAIRSTAT')
            print(state['pairs'][0],state['stats'],flush=True)
    finally:
        query(c,'MEM 1 0')
        (folder/'memory.json').write_text(json.dumps(states,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--folder',type=Path,required=True)
    p.add_argument('--port',required=True)
    args=p.parse_args()
    with (args.folder/'memory.log').open('w') as log:
        c=Client(args.port,log)
        try:
            capture(c,args.folder)
        finally:
            c.s.close()
