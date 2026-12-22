"""Check independently derived transition tables and intended pin failures."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, require
from task_families.sample_history.verify import Grade, design, score
from task_families.sample_history import timebase, decimator, retention
from .gates import Gate


def prediction(d, mode, s, row):
    """Second calculation on the same state representation, independent of step()."""
    if row[0]:
        return None, (0,)*len(d.OUTPUTS)
    if d==timebase:
        prev = 0 if s is None else s
        distance = (row[2]-prev) & 15
        gap = int(row[1] and s is not None and distance>5)
        advance = row[1]-gap
        if advance or (gap and mode=='resync'):
            s = row[2] if gap else (prev+distance) & 63
        return s, (advance, gap, s or 0)
    if d==decimator:
        if not row[1]:
            return s, (0,0,0)
        val = (row[2]^8)-8
        if s is None:
            return val, (0,0,0)
        acc = 5*s-3*val
        q, r = divmod(abs(acc),4)
        inc = r>2 or (r==2 and (mode=='away' or q%2))
        z = (-1 if acc<0 else 1)*(q+inc)
        result = 7 if z>7 else 8 if z< -8 else z & 15
        return None, (1,result,int(not -8<=z<=7))
    require(d==retention,'No independent reference')
    _, power, write, save, data = row
    slot, count, value = s or (0,2,0)
    pins = value if power and not count else 0
    outputs = int(not power or count!=0), int(power and count==1), pins
    if not power:
        state = (slot,2,0) if slot else None
    elif count==2:
        state = slot,1,0
    elif count==1:
        state = slot,0,slot
    else:
        if save and mode=='before':
            slot = value
        if write:
            value = data
        if save and mode=='after':
            slot = value
        state = slot,0,value
    return state, outputs


def tables():
    for d in design.DEVICES:
        counts = {}
        for mode in d.RULES:
            states = dict(score.paths(d,mode))
            rows = []
            for s,path in states.items():
                here = None
                for x in path:
                    here, _ = prediction(d,mode,here,x)
                require(here==s, 'Unreached reference state')
                for x in score.alphabet(d):
                    after, out = prediction(d,mode,s,x)
                    require(after in states and (after,out)==d.step(mode,s,x), 'Transition disagreement')
                    rows.append((s,x,after,out))
            counts[mode] = dict(states=len(states), transitions=len(rows), table=fingerprint(repr(rows)))
        for a,b in combinations(d.RULES,2):
            state = [None,None]
            for i,row in enumerate((d.RESET,*d.PROBES)):
                outputs = []
                for j,mode in enumerate((a,b)):
                    state[j],y = prediction(d,mode,state[j],row)
                    outputs.append(y)
                if outputs[0]!=outputs[1]:
                    break
            else:
                raise ValueError('Common input did not distinguish the specifications')
            for observer in (False,True):
                left,right = (design.Sample(d.FAMILY,m,observer) for m in (a,b))
                for start in ('design','scaffold','shared','rewrite','compound'):
                    require(left.source(start)==right.source(start),'Unintended starter cue')
                require(left.source('shared')!=left.source('rewrite'),'Identical expression')
            yield dict(family=d.FAMILY, modes=counts, pair=[a,b], first_difference=i)


def onset(info, result):
    if info['stage']=='heldout':
        return
    c = next(c for c in design.objects() if c.name==info['task'])
    # The first divergence must be on the specified fault event, even for a
    # compound mutant whose other error can mask it in later cycles.
    first, second = {timebase:(7,6), decimator:(2,7), retention:(8,5)}[c.device]
    index = dict(shared=first, rewrite=first, state=second, compound=min(first,second))[info['control']]
    require(result['index']==index, 'Unrelated first failure')
    if c.observer:
        require((result['expected'],result['actual'])==('0','1'),'Wrong clean-trace alarm')


GATE = Gate(Grade,onset)
audit = GATE.audit


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    print(freeze(args.out/'tables.jsonl',tables()))
    print(freeze(args.out/'open.jsonl',GATE.run(args.prefix)))
