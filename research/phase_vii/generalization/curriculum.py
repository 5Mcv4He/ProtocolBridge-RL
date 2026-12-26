"""Controlled repair training. Same answer, spec and draft marginals, different pairings."""
import random
from collections import Counter
from pathlib import Path
import sys
from research.phase_vi.pipeline import write
from research.phase_vi.assets import require

def instruction(target):
    return ('Repair the faulty RTL. Output exactly one continuous assignment '
            f'assign {target} = expression; using the existing signals. No explanations.')


def verbal(name,value):
    return name+(' high' if value else ' low')


def training(groups=48):
    outputs=['fire','issue','update','start','advance','send','drop','complete']
    names=['invalid','wait_q','pause','empty','armed','next_q','permit','limit_q','cancel',
           'live','overflow','gate','logged','defer','blocked','request_in','stale','fault_q',
           'hold','expired','frozen','drain','override','queued','last','free','busy_q','arrive']
    rng=random.Random(83219)
    records={a:[] for a in ['last','varied','mixed']}
    for j in range(groups):
        dest=outputs[j%len(outputs)]
        a,b,c,d = rng.sample(names,4)
        mode=j%4
        def render(v):
            left,right=bool(v&2),bool(v&1)
            x=('' if left else '!')+b
            y=('' if right else '!')+c
            text=[f'{a} && {x} && {y}',f'!{a} && {x} && {y}',
                  f'{a} && ({x} || {y})',f'!{a} && {d} && {x} && {y}'][mode]
            return f'assign {dest} = {text};'
        def spec(v):
            x,y=verbal(b,v&2),verbal(c,v&1)
            rule=[f'{a} high, {x} and {y}',f'{a} low, {x} and {y}',
                  f'{a} high and at least one of {x} or {y}',f'{a} low, {d} high, {x} and {y}'][mode]
            return f'Assert {dest} exactly when {rule}.'
        # The same four wrong starts occur in every arm. Vary which rule is paired
        # with each one. A one-bit flip is enough in last and varied.
        masks={'last':[1]*4,'varied':[1 if (j//4+j)%2 else 2]*4,
               'mixed':[[1]*4,[2]*4,[3]*4][j%3]}
        # Complementary start assignments on a square must be a permutation.
        for arm in masks:
            require(sorted(v^mask for v,mask in enumerate(masks[arm]))==list(range(4)),arm)
            for v,mask in enumerate(masks[arm]):
                start=render(v^mask)
                prompt=(instruction(dest)+'\n'+spec(v)+'\n'+
                    f'module cell_{j}(input wire {a},{b},{c},{d}, output wire {dest});\n'+
                    start+'\nendmodule')
                records[arm].append(dict(group=j,truth=v,mask=mask,start=start,prompt=prompt,answer=render(v)))
    for arm,rows in records.items():
        require(Counter(r['start'] for r in rows)==Counter(r['start'] for r in records['last']),'start drift')
        require([r['answer'] for r in rows]==[r['answer'] for r in records['last']],'label drift')
    return records


if __name__=='__main__':
    write(Path(sys.argv[1]),training())
