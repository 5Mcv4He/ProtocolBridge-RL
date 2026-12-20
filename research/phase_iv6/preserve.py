"""Exercise all four byte enables with an asymmetric previous word and an overlapping read."""
from .restart import design, simulate, strip_comments
from .coverage import require
from research.phase_ii.challenge import bench

THIRD = '1bda074ee854383e1fa9be68500131a4904b6d0aa6c1ab155c8b941cd305c8d3'


def material(mask):
    from pathlib import Path
    old, new = 0x12345678, 0xedcba987
    expected = int.from_bytes(bytes((old if mask & (1<<i) else new) >> (8*i) & 255
                                    for i in range(4)), 'little')
    rows = [
        (1,0,0,0,0,0,0,0,0,0,0,0,0),
        (0,0,0,1,0,0,0,0,0,0,0,0,1024),
        (0,0,0,0,0,1,old,0,0,0,0,0,1024),
        (0,0,0,1,0,0,0,0,0,0,0,0,1024),
        (0,0,0,0,0,1,new,mask,1,0,0,0,1536),
        (0,0,0,0,0,0,0,0,0,0,1,expected,2016),
    ]
    _,vectors,n = bench(rows,(1,1,1,1,1,1,32,4,1,1,1,32,11),'')
    tb = Path(design.__file__).with_name('monitor.sv').read_text().replace('N_ROWS',str(n))
    return tb,vectors,n


def controls(prefix,src):
    p = design.Profile(True,True,True)
    original = ','.join('{8{mask[%d]}}' % i for i in range(4))
    fixed = ','.join('{8{mask[%d]}}' % i for i in reversed(range(4)))
    require(src.count(original)==1,'Unrecognized byte mapping')
    cases = {k:p.program(k) for k in design.LEGAL}
    cases.update(submitted=src,research_edit=src.replace(original,fixed))
    results = {}
    for k,s in cases.items():
        for mask in range(16):
            r = simulate(prefix,material(mask),strip_comments(s))
            diff = mask ^ int(f'{mask:04b}'[::-1],2)
            if k=='submitted' and diff:
                require(r['status']=='counterexample' and r['index']==5 and
                        r['actual']==f'111111{diff:04b}1','Wrong affected byte')
            else:
                require(r['status']=='pass','Incorrect control')
            results[k,mask] = r['status']
    return results
