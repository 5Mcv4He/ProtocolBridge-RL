"""Follow up historical failures that survived a word-only handoff test."""
from hashlib import sha256
from pathlib import Path
from . import handoff
from .coverage import require


def selected(records):
    for r in records:
        if r['control']!='submission':
            continue
        if all(r['industrial'][z]['observation']['status']=='pass' for z in handoff.MODES):
            yield r


def transfer(c, unknown):
    from research.phase_ii import transfer as oracle
    from research.phase_ii.challenge import bench
    vectors = []
    for width in c['transfer_bytes']:
        for base in (0,c['size']-4):
            for lane in range(0,4,width):
                offset = base+lane
                mask = ((1<<width)-1)<<lane
                vectors.append((c['base']+offset,{1:0,2:1,4:2}[width],1,base,mask,
                                0xb7810df4^offset,3,0,1,0,int(unknown)))
    body = Path(oracle.__file__).with_name('ahb.sv').read_text()
    return bench(vectors,(32,3,1,32,4,32,4,1,1,1,1),body)


def jobs(combined, records):
    chosen = {r['case']:r for r in selected(records)}
    tasks = set()
    for c,k,label,src,y in handoff.cases(combined):
        if k not in chosen:
            continue
        r = chosen.pop(k)
        require(r['source']==sha256(src.encode()).hexdigest() and r['original']==y and
                label=='submission','Wrong bridge submission')
        if r['task'] not in tasks:
            tasks.add(r['task'])
            for name,fault in [('reference',0),('leak',6)]:
                if fault and 1 not in c['transfer_bytes']:
                    continue
                yield c,r['task']+'-'+name,name,handoff.transfer.generate.reference(c,fault=fault)
        yield c,k,label,src
    require(not chosen,'Missing handoff survivor')
