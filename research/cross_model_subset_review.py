"""Replay the first paired FIFO isolation reductions, without using held-out outcomes."""
import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME, read, require, sha
from research.cross_model_v1 import exchange
from scripts.exchange_reduction_v1 import deletion_only
from task_families.diagnostics_v1 import objects
from task_families.fifo_subset_v1 import sweep

PAIR = '5a75e608c007a3d2a313-01'
TASK = 'subset_isolate_fifo_checker_d3_v1'
ROOT = HOME/'paired-study'


def signature(c, seq):
    names = ('direct',) + objects.controls(c)
    return {k:tuple(objects.predict(c, seq, k)) for k in names}


def successes(c, start):
    proof = read(sweep.PROOF)
    expected = read(sweep.STUDY)['offline']
    require(proof['actual']==expected and proof['observed']==3145728
            and proof['compile_exit']==proof['simulation_exit']==0, 'Incomplete industrial sweep')
    counts = expected['counts']['isolate']
    winners = []
    for length in sorted(map(int, counts)):
        old = len(winners)
        for ix in combinations(range(len(start)), length):
            seq = [start[i] for i in ix]
            if len(set(signature(c,seq).values()))==5:
                winners.append(seq)
        require(len(winners)-old==counts[str(length)], 'Count disagrees with hardware')
    return winners


def reach(start, seq, winners):
    require(seq and deletion_only(start,seq), 'Not a legal deletion')
    return sum(deletion_only(seq,target) for target in winners)


def reinstatements(start, seq, winners):
    """One-row insertions from the full capture. Repeated idle/reset rows can be ambiguous."""
    options = []
    for row in sorted({tuple(r) for r in start}):
        for i in range(len(seq)+1):
            trial = seq[:i]+[list(row)]+seq[i:]
            if deletion_only(start,trial) and (n:=reach(start,trial,winners)):
                options.append(dict(after_rows=i,op=row[0],reachable_minima=n))
    return options


def replay(path, c, start, winners, sufficient):
    row = read(path)
    info = exchange.analyze(row)
    require(info['trial']==path.stem and info['task']==TASK and info['reward']==0
            and info['submitted'] and json.loads(row['initial']['tests.json'])==start,
            'Changed study pair')
    raw = row['initial']['tests.json']
    events = []
    for e in row['trace']:
        if not e['executed']:
            continue
        action = e['action']
        tool = action['tool']
        if tool=='edit':
            raw = action['content']
        if tool not in ('test','submit'):
            continue
        terminal = tool=='submit'
        digest = sha256(raw.encode()).hexdigest()
        receipt = row['terminal'] if terminal else e['observation']
        require(digest==receipt['source_sha256'] and receipt['category']=='insufficient_detection',
                'Mismatched failed attempt')
        seq = objects.parse(c,raw.encode())
        scores = signature(c,seq)
        collisions = [[x,y] for x,y in combinations(scores,2) if scores[x]==scores[y]]
        accessible = reach(start,seq,winners)
        require(collisions or len(seq)>len(winners[0]), 'Unexpected failure')
        event = dict(index=e['action_index'],tool=tool,source=digest,rows=len(seq),
                     distinct=len(set(scores.values())),collisions=collisions,
                     reachable_minima=accessible,reachable_sufficient=reach(start,seq,sufficient),
                     same_rows_as_start=seq==start)
        if terminal:
            require(raw==row['submission'] and receipt['checked']==6*len(seq)
                    and receipt['compile_exit']==receipt['simulation_exit']==0
                    and receipt['verification_complete'], 'Incomplete terminal checks')
            if not accessible:
                event['offline_single_row_restorations']=reinstatements(start,seq,winners)
        else:
            event['delivered']=e['observation_delivered']
        events.append(event)
    require(events[-1]['tool']=='submit' and len(events)==info['tests']+1,'Missing actions')
    return dict(projection=sha(path),events=events)


def hardware(c, start, compiler, runtime):
    # Independent local execution of the frozen six-device sweep, no new industrial verdict.
    source = sweep.bench(c,start)
    frozen = read(sweep.PROOF)
    require(sha256(source).hexdigest()==frozen['bank'], 'Changed six-device bank')
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'scan.sv').write_bytes(source)
        subprocess.run([*compiler,'-g2012','-o','scan','scan.sv'],cwd=tmp,check=True,timeout=15)
        log = subprocess.check_output([*runtime,'scan'],cwd=tmp,text=True,timeout=100)
    verified = sweep.analyze(c,start,log,frozen['actual'])
    require(verified.items()<=frozen.items(), 'Replay differs from industrial evidence')
    return sha256(('\n'.join(x for x in log.splitlines() if x.startswith('PB_'))+'\n').encode()).hexdigest()


def report(root):
    z,_,_,path,start = sweep.parent('isolate')
    proof = read(sweep.PROOF)
    c = z['contract']
    require(sha(path)==proof['source'] and sha(sweep.PLAN)==proof['plan'], 'Changed capture')
    sufficient = successes(c,start)
    winners = [s for s in sufficient if len(s)==len(sufficient[0])]
    arms = {name:replay(root/'training'/f'{name}-{PAIR}.json',c,start,winners,sufficient)
            for name in ('deepseek','qwen')}
    return dict(task=TASK,industrial=sha(sweep.PROOF),capture=sha(path),
                minimum=len(winners[0]),minimum_masks=len(winners),sufficient_masks=len(sufficient),arms=arms)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--simulate',action='store_true')
    args=p.parse_args()
    saved=read(ROOT/'subset-review.json')
    data=report(ROOT)
    require(saved==dict(data,local_replay=saved['local_replay']),'Changed analysis')
    if args.simulate:
        z,_,_,_,start=sweep.parent('isolate')
        require(hardware(z['contract'],start,['iverilog'],['vvp'])==saved['local_replay'],
                'Different output pins')
    print(data['task'],data['minimum'],data['minimum_masks'])
