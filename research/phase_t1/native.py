"""Six sampled_cell contracts under an RTL adapter with the original independent monitor."""
import argparse
from functools import lru_cache
from pathlib import Path
import re
import time
from research.phase_ii import challenge
from research.phase_t0.audit import dump,file_digest
from research.phase_t0.data import write_rows
from task_families.lin_service import logic
from task_families.sampled_cell import generate,verify,controls
from .history import fingerprint


def version():
    files=[Path(x.__file__) for x in (generate,verify,logic,controls,challenge)]
    files+=[verify.BANK,Path(__file__),Path('research/phase_iii/settling.py')]
    return {str(f.resolve().relative_to(Path.cwd())):file_digest(f) for f in files}


def spec(cell,start):
    return (f"Binary inputs: {' '.join(cell.pins)}. All combinations legal. Output exactly one assign decision = expression; "
            "Use only these inputs, parentheses and bitwise ~ & | ^. No constants or comments.\n"
            "Independent initially low receiver. If launch=0 the line stays low. Otherwise it crosses high at "
            "1.6982 ns if slow=0 or 2.3913 ns if slow=1. Sample at 2 ns if late=0 or 3 ns if late=1. "
            "State inputs precede the edge. reset forces decision to zero. "
            +generate.RULES[cell.kind][1]+'\nRepair this faulty control equation:\n'+start)


def parse(cell,text):
    if "'" in text or '^~' in text or '~^' in text:
        raise logic.Invalid('operator')
    return logic.parse(text.encode(),cell.pins,['decision'])[0]


@lru_cache(None)
def truth(cell):
    return tuple(cell.truth(b) for b in cell.rows())


@lru_cache(maxsize=4096)
def behavior(cell,text):
    tree=parse(cell,text)
    return tuple(logic.evaluate(tree,dict(zip(cell.pins,b))) for b in cell.rows())


@lru_cache(maxsize=4096)
def run(cell,text,prefix):
    received=behavior(cell,text)
    n=len(cell.pins)
    rtl=(f'module decide(input [{n-1}:0] pins, output b);\nwire {",".join(cell.pins)},decision;\n'
         f'assign {{{",".join(cell.pins)}}}=pins;\n{text}\nassign b=decision;\nendmodule\n')
    result=challenge.simulate(prefix,verify.material(cell,'terminal'),rtl)
    wrong={i for i,(v,w) in enumerate(zip(received,truth(cell),strict=True)) if v!=w}
    if wrong:
        k=max(wrong)
        assert result['status']=='counterexample' and result['index']==(1<<n)-1-k
        assert int(result['expected'])==truth(cell)[k] and int(result['actual'])==received[k]
    else:
        assert result['status']=='pass' and result['observations']==1<<n
    return wrong


def assess(row,text,prefix):
    cell=generate.Cell(row['object'])
    result=dict(delivered=bool(text.strip()),syntax=False,compiled=None,executable=False,
                reward=None,total=len(truth(cell)),errors=None,boundary_errors=None,
                eliminated=None,new_errors=None,timeout=False,category='invalid')
    try:
        wrong=run(cell,text,prefix)
    except logic.Invalid:
        return result
    old=run(cell,row['initial'],prefix)
    edges={i for i,p in enumerate(cell.rows()) if p[:4]==(1,1,0,0)}
    result.update(syntax=True,compiled=True,executable=True,reward=int(not wrong),
                  category='wrong' if wrong else 'pass',errors=len(wrong),boundary=len(edges),
                  boundary_errors=len(wrong&edges),original=len(old),
                  eliminated=len(old-wrong),new_errors=len(wrong-old))
    return result


def law(cell,event):
    # Independent derivation from public sampling and state rules, no verifier outputs as input.
    x=f'({event})'
    body=dict(irq_set=f'(enable & {x}) | (~clear & pending)',
              irq_clear=f'~clear & ({x} | pending)',
              drop=f'~retry & full & ~take & {x}',
              spill=f'(~clear & overflow) | ({x} & full)',
              rise=f'arm & ~flush & {x} & ~prev',
              filter=f'(({x} & prev) | ({x} & older) | (older & prev)) & ~acknowledged')[cell.kind]
    return f'assign decision = ~reset & ({body});'


def build(prefix,out):
    out.mkdir()
    data=[]
    for kind in generate.RULES:
        cell=generate.Cell(kind)
        assert len(list(controls.qualify(cell,prefix)))==12
        target=law(cell,'launch & (late | ~slow)')
        assert not run(cell,target,prefix)
        starts=[law(cell,event) for event in ['launch','launch & ~slow','launch & late',
                 'launch & (slow | late)','~launch & (late | ~slow)']]
        for pin in ['reset']+cell.pins[4:]:
            starts.append(re.sub(r'\b'+pin+r'\b','(~'+pin+')',target))
        used=set()
        for start in starts:
            value=behavior(cell,start)
            if value==truth(cell) or value in used:
                continue
            used.add(value)
            row=dict(id=cell.name+'-'+str(len(used)),contract=cell.name,object=kind,
                     behavior=fingerprint([cell.pins,truth(cell)]),level='native',form='repair',
                     initial=start,answer=target,prompt=spec(cell,start))
            assert assess(row,start,prefix)['reward']==0
            assert assess(row,target,prefix)['reward']==1
            assert assess(row,'',prefix)['reward'] is None
            data.append(row)
            if len(used)==8:
                break
        assert len(used)==8
    stamp=write_rows(out/'native.jsonl',data)
    dump(out/'manifest.json',dict(checker=version(),files=dict(native=stamp),n=len(data),
         behaviors=len(set(x['behavior'] for x in data)),scope='same requirements, RTL submission'))
    print(stamp,len(data))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('prefix','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    build(a.prefix,a.out)
