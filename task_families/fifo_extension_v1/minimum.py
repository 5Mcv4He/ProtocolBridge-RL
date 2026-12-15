"""Minimum diagnostic extension of a legal full exchange by exact equality classes."""
from collections import defaultdict
import json
from pathlib import Path

from task_families.diagnostics_v1.objects import LEGAL, controls, parse, predict
from task_families.diagnostics_v2 import pool
from task_families.diagnostics_v3.pool import HOME, ROOT, require, sha, read
from research.trajectory_uses import load_training

BASE = 'fifo_checker_d3_v1'
GOAL = 'isolate'
FAULTS = ('reject_full_exchange','no_identity_check','compare_new_id','clear_error_on_idle')


def classes(traces):
    return tuple(traces.index(t) for t in traces)


def signature(c, rows):
    outputs = [predict(c,rows,k) for k in LEGAL+controls(c)]
    require(outputs[0]==outputs[1], 'Legitimate checkers disagree')
    return classes(outputs[1:])


def alphabet(prefix):
    # Compare an arbitrary byte with the queued heads or with this cycle's
    # incoming value. At most two new names are observable in one transition.
    ids = sorted({v for _,a,b in prefix for v in (a,b)})
    new = [v for v in range(256) if v not in ids][:2]
    yield [0,0,0]
    yield [4,0,0]
    for a in ids+new[:1]:
        yield [1,a,0]
        for b in ids+new[:1]+([new[1]] if a==new[0] else []):
            yield [2,a,b]
            yield [3,a,b]


def minimum(c, prefix):
    require(c['depth']==3 and controls(c)==FAULTS and len(prefix)==4 and
            [v[0] for v in prefix]==[1,1,1,3] and prefix[-1][2]==prefix[0][1], 'Wrong prefix')
    # A short constructive bound. Exhaust all shorter lengths modulo renaming.
    first,second = prefix[1][1],prefix[2][1]
    if prefix[-1][1]==prefix[-1][2]:
        suffix = [[2,first^1,first],[2,second,second^1],[0,0,0]]
    else:
        suffix = [[4,0,0],[1,1,0],[2,2,2],[0,0,0]]
    require(len(set(signature(c,prefix+suffix)))==5,'Witness does not separate')
    counts = [0]*len(suffix)

    def visit(rows):
        size = len(rows)-len(prefix)
        counts[size] += 1
        require(len(set(signature(c,rows)))<5,'Shorter witness found')
        if size+1<len(suffix):
            for row in alphabet(rows):
                visit(rows+[row])
    visit(prefix)
    return suffix,counts


def select():
    _,_,_,design = pool.material(BASE,GOAL)
    c = design['contract']
    by_effect = defaultdict(list)
    for group in ('C','D'):
        path = HOME/group/'results.json'
        for row in read(path)['rows']:
            if row['base_task_id']!=BASE or row['outcome']['reward']!=1:
                continue
            folder = path.parent/'exchange'/row['trial_id']
            record, = load_training(folder/'manifest.json',row['manifest_sha256'])
            raw = folder/record['final_submission']['file']
            require(row['grade_bound'] and sha(raw)==row['final_sha256']==record['final_submission']['sha256']
                    and row['goal']=='shortest_exchange' and row['grade_audit'][-1]['verification_complete']
                    and row['grade_audit'][-1]['source_sha256']==sha(raw),'Unverified prefix')
            prefix = parse(c,raw.read_bytes())
            by_effect[signature(c,prefix)].append((row, raw, prefix))
    return by_effect


def derive():
    groups = []
    _,_,_,design = pool.material(BASE,GOAL)
    for effect,entries in select().items():
        row,raw,prefix = entries[0]
        suffix,counts = minimum(design['contract'],prefix)
        groups.append(dict(effect=list(effect),selected=row['trial_id'],source=sha(raw),
                           origins=[r['trial_id'] for r,_,_ in entries],checked=counts,
                           extra=len(suffix),reset_required=effect[1]==effect[3]))
    return groups


if __name__=='__main__':
    print(json.dumps(derive(),indent=2))
