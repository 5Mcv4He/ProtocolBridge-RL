"""Derive an address-only stimulus repair from a paired AHB isolation failure."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from research import cross_model_search as search
from research.cross_model_checkpoint import read, sha, require
from research.cross_model_v1 import exchange
from task_families.diagnostics_v1 import objects

KEY = '5be10632c51077101a6e-01'
TASK = 'diag_isolate_a2p_r2_carry_small_lanes_v1'
ROOT = search.ROOT
LAB = ROOT/'lane-repair.json'


def seed(root):
    path = root/'training'/f'qwen-{KEY}.json'
    row = read(path)
    info = exchange.analyze(row)
    receipt = row['terminal']
    raw = row['submission'].encode()
    require(info['trial']==path.stem and info['provider']=='qwen' and info['task']==TASK
            and info['submitted'] and info['reward']==0 and receipt['category']=='insufficient_detection'
            and receipt['source_sha256']==sha256(raw).hexdigest(), 'Unverified parent')
    c,goal,initial = search.definition(row['task'])
    require(goal=='isolate' and initial==row['initial'], 'Parent objective changed')
    return row,c,objects.parse(c,raw)


def scope(c, parent, raw):
    seq = objects.parse(c,raw)
    require(len(seq)==len(parent) and all(b==d for (_,b),(_,d) in zip(seq,parent))
            and sum(x!=y for x,y in zip(seq,parent))<=1, 'Only one address may change')
    return seq


def material(root, folder=None):
    row,c,start = seed(root)
    spec = row['initial']['spec.md']+"""
## Repair a captured test sequence

Keep every transfer size in its original position. Keep the same number
of transfers. You may change at most one system byte address. All the
alignment, window and pairwise isolation requirements above still apply.
"""
    raw = row['submission'].encode()
    if folder is not None:
        folder.mkdir(parents=True,exist_ok=False)
        (folder/'tests.json').write_bytes(raw)
        (folder/'spec.md').write_bytes(spec.encode())
    return dict(base=c['task_id'],task=TASK,parent=row['trial'],starter=sha256(raw).hexdigest(),
                spec=sha256(spec.encode()).hexdigest(),sizes=[n for _,n in start])


def outcomes(c, rows):
    # Compute the observable pins directly from byte offsets, separately from map_request.
    pins = {k:[] for k in objects.LEGAL + objects.controls(c)}
    for addr,size in rows:
        word,lane = divmod(addr-c['base'],4)
        strobe = sum(1<<j for j in range(lane,lane+size))
        for key in pins:
            offset = {'global':addr-addr%4,'xor4':(word^1)*4,
                      'unaligned_local':word*4+lane}.get(key,word*4)
            pins[key].append(16*offset+(15 if key=='all_bytes' else strobe))
    require(all(tuple(v)==tuple(objects.predict(c,rows,k)) for k,v in pins.items()), 'Pin disagreement')
    return len({tuple(v) for v in pins.values()})


def enumerate_changes(c, start):
    counts = Counter()
    rows = Counter()
    for i,(old,size) in enumerate(start):
        for addr in range(c['base'], c['base']+c['size']-size+1, size):
            if addr==old:
                continue
            seq = start[:i]+[[addr,size]]+start[i+1:]
            raw = json.dumps(seq).encode()
            require(scope(c,start,raw)==seq, 'Lost legal change')
            count = outcomes(c,seq)
            counts[str(count)]+=1
            if count==5:
                rows[str(i+1)]+=1
    return dict(distinct=dict(counts),successful_rows=dict(rows))


def cases(c,start):
    require(start[-1]==[16436,2] and len(start)==8, 'Different starter')
    fixed = start[:-1]+[[16438,2]]
    return dict(parent=start,other_word=start[:-1]+[[16432,2]],upper_half=fixed,
                size_change=start[:-1]+[[16439,1]],two_changes=[start[1]]+fixed[1:],
                shorter=fixed[1:],unaligned=start[:-1]+[[16437,2]])


def report(root=ROOT,compiler=None,runtime=None):
    row,c,start = seed(root)
    pair = {}
    for name in ('deepseek','qwen'):
        f = root/'training'/f'{name}-{KEY}.json'
        other = read(f)
        require(other['initial']==row['initial'] and other['trial']==f.stem,'Not a matched pair')
        replay = search.analyze(other,compiler,runtime)
        pair[name] = dict(projection=sha(f),attempts=[dict(status=e['status'],pairs=len(e['covered'])
                          if 'covered' in e else None) for e in replay['events']])
    controls = {}
    for label,seq in cases(c,start).items():
        raw = json.dumps(seq).encode() if label!='parent' else row['submission'].encode()
        try:
            checked = scope(c,start,raw)
        except ValueError:
            require(label in ('two_changes','size_change','shorter','unaligned'),'Unexpected rejection')
            controls[label]=dict(status='invalid',reward=None)
            continue
        require(label in ('parent','other_word','upper_half'), 'Change escaped scope')
        result = search.probe(c,'isolate',checked,'terminal',compiler,runtime)
        count = outcomes(c,checked)
        require(result['reward']==int(count==5)==int(label=='upper_half') and result['checked']==6*len(seq),
                'Unexpected witness')
        controls[label]=dict(status='eligible',reward=result['reward'],distinct=count,
                             checked=result['checked'],bench=result['bench'],source=sha256(raw).hexdigest())
    return dict(schema='paired-lane-repair-v1',condition=material(root),pair=pair,
                changes=enumerate_changes(c,start),controls=controls,industrial_admission=False,model_starts=0)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--simulate',action='store_true')
    cli.add_argument('--starter',type=Path)
    args=cli.parse_args()
    result=report(ROOT,['iverilog'] if args.simulate else None,['vvp'] if args.simulate else None)
    require(result==read(LAB),'Changed controls')
    if args.starter:
        material(ROOT,args.starter)
    print(result['changes'])
