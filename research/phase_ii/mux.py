"""Independent single-transfer AHB target-isolation test, including 2**32 endpoint."""
import argparse
import json
from pathlib import Path
import re

from task_families.ahb_router_v1 import generate, materials, policy
from .audit import fingerprint, require
from .challenge import bench, simulate
from .report import ck, load, STUDY


def submissions(families):
    for r in load()[0]:
        if r['family'] not in families or not r['submitted']:
            continue
        doc=ck.read(STUDY/'training'/(r['trial']+'.json'))
        spec=doc['initial']['spec.md']
        src=doc['submission']
        require(fingerprint(spec)==r['spec'] and fingerprint(src)==r['source'],'Source mismatch')
        yield r,spec,src


def contract(task,text):
    windows=[[int(a,16),int(b,16)-int(a,16)] for a,b in
             re.findall(r'Target \d: \[(0x\w+), (0x\w+)\)',text)]
    sizes=json.loads(re.search(r'supported sizes are (\[.*?\])',text)[1])
    c=dict(task_id=task,windows=windows,transfer_bytes=sizes,delivery='rtl_implementation')
    require(generate.spec(c)==text,'Unsupported routing contract')
    return c


def patterns(c):
    addresses={0,0xfffffffc}
    for start,length in c['windows']:
        addresses.update(start+offset for offset in (-4,0,4,length-4,length))
    for word in sorted(x for x in addresses if 0<=x<2**32):
        for size in (2,1,0):
            n=1<<size
            for lane in range(0,4,n):
                a=word+lane
                sel=local=0
                for i,(base,length) in enumerate(c['windows']):
                    if n in c['transfer_bytes'] and base<=a and a+n<=base+length:
                        sel=1<<i
                        local=word-base
                for wr in (0,1):
                    for wait,err in ([(7,0),(0,1),(0,0)] if sel else [(0,1)]):
                        yield (a,size,wr,sel,local,((1<<n)-1)<<lane,0x8745ab09^a,wait,err)


def material(c):
    n=len(c['windows'])
    body=Path(__file__).with_suffix('.sv').read_text().replace('TARGET_COUNT',str(n))
    return bench(patterns(c),(32,3,1,n,32,4,32,3,1),body)


def entries():
    seen=set()
    for row,text,src in submissions({'ahb_router_v1'}):
        task=row['task']
        c=contract(task,text)
        if task not in seen:
            seen.add(task)
            for name,fault,reg in materials.CONTROLS:
                # No reset in flight. Full strobes are correct on word-only writes.
                if fault==7 or (fault==6 and c['transfer_bytes']==[4]):
                    continue
                yield c,name,materials.reference(c,reg,fault),'counterexample' if fault else 'pass'
        yield c,row['trial'],src,None


def run(prefix):
    for c,name,src,required in entries():
        require(not policy.source_policy(src,c),'Unqualified source '+name)
        mat=material(c)
        result=simulate(prefix,mat,src)
        yield dict(task=c['task_id'],case=name,source=fingerprint(src),bench=fingerprint(mat[0]),
                   vectors=fingerprint(mat[1]),required=required,**result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prefix',type=Path)
    for result in run(p.parse_args().prefix):
        print(json.dumps(result,sort_keys=True),flush=True)
