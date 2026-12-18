"""Reapply delivered sequences and exact constrained patches on an independent pin bench."""
import argparse
import json
from pathlib import Path
from .audit import fingerprint,require
from .challenge import bench,simulate
from .mux import submissions
from .report import ck, STUDY

WIDTH=(1,32,32,4,5,5,5,5,1)
FIX=Path('fixtures')


def single(rows):
    require(1<=len(rows)<=32,'Wrong length')
    for row in rows:
        require(len(row)==9 and all(type(x) is int for x in row) and row[1]%4==0
                and (row[0] or not any(row[3:6])) and max(row[4:8])<=16,'Invalid row')
    return bench(rows,WIDTH,Path(__file__).with_suffix('.sv').read_text())


def patch(kind):
    if kind=='003':
        text=Path(__file__).with_name('credit.sv').read_text()
        return text.replace('WRITE_DEPTH','2').replace('READ_DEPTH','2'),'',4040
    rows=[]
    for i in range(16):
        wr=int(kind=='001')
        rows.append([wr,i*4,0xaabbcc00+i,i*wr,(i%3)*wr,((i+1)%3)*wr,i%4,i%6,i%2])
    return single(rows)


def cases():
    for r,_,src in submissions({'structured-stimulus-task-v1'}):
        plan=json.loads(src)
        require(list(plan)==['transactions'],'Unexpected fields')
        mat=single(plan['transactions'])
        names=('bad_error','bad_backpressure') if 'timing' in r['task'] else ('bad_strobe','bad_read_data')
        for name in ('reference',*names):
            yield r,name,mat,(FIX/(name+'.sv')).read_text()
    seen=set()
    for r,_,src in submissions({'axil_to_apb4_001','axil_to_apb4_queue_003','axil_to_apb4_decoupled_004'}):
        kind=r['family'][-3:]
        mat=patch(kind)
        ref=((FIX if kind=='001' else FIX/('task'+kind))/'reference.sv').read_text()
        starter=ck.read(STUDY/'training'/(r['trial']+'.json'))['initial']['bridge.sv']
        if kind not in seen:
            seen.add(kind)
            yield r,'legal',mat,ref
            yield r,'injected',mat,starter
        allowed=[ref,ref.removesuffix('\n')]
        if kind=='003':
            allowed.append(ref.replace('case({apush,bpop})',"case({apush,1'b0})").removesuffix('\n'))
        require(src in allowed,'Unknown source delta')
        yield r,'submission',mat,src


def run(prefix):
    for r,name,mat,src in cases():
        yield dict(task=r['task'],case=r['trial'],control=name,artifact=r['source'],
                   source=fingerprint(src),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                   **simulate(prefix,mat,src))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prefix',type=Path)
    for result in run(p.parse_args().prefix):
        print(json.dumps(result,sort_keys=True),flush=True)
