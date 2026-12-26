"""Confirm placement at depth two, excluding the earlier contracts and byte-panel parents."""
from pathlib import Path
import json
import random
import sys
from dataclasses import asdict
from research.phase_vi.pipeline import read,write
from research.phase_vi.sequences import pin,require,Sequence,fresh,WORDS
from .placement import Layout


def selection(index, blocked, panel):
    rng = random.Random(7023)
    used = {p['sha'] for p in blocked}|{h for x in panel for h in x['parents']}
    contracts = {p['contract'] for p in blocked}
    choices = {}
    for row in index:
        if row['length']==2 and not any(p['sha'] in used or p['contract'] in contracts for p in row['parents']):
            choices.setdefault(row['family'],[]).append(row)
    for name in sorted(choices):
        row = rng.choice(choices[name])
        require(not any(p['sha'] in used or p['contract'] in contracts for p in row['parents']),name)
        used.update(p['sha'] for p in row['parents'])
        contracts.update(p['contract'] for p in row['parents'])
        yield row


def replicate(v, root):
    out = root/'repeat'
    index = list(map(json.loads,Path('experiments/phase-vi/sequence-index.ndjson').read_text().splitlines()))
    blocked = [q for x in root.glob('probes/probe_*/gate') for q in read(x)['parents']]
    order = []
    rng = random.Random(734)
    for row in selection(index,blocked,read(root/'bytes.json')):
        job = Sequence(**read(v/'allpairs'/row['task']/'job'))
        require(job.name==row['task'] and job.parents==row['parents'],'Parent drift')
        x,y = fresh(job.ref),fresh(job.second)
        i = next(i for i in range(len(x)) if x[i]!=y[i])
        word = WORDS[i]
        require(len(word)==2,'Depth mismatch')
        a,b = int(x[i],2),int(y[i],2)
        report = ('One shortest input word is '+json.dumps(word)+'. All shortest solutions still count.\n'
                  +'Measured output buses after decimal conversion for that word:\n'
                  +f'B (decimal): {b}\nA (decimal): {a}\n')
        checks = [job.grade(json.dumps([word,u,w])) for u,w in ((b,a),(a,b))]
        require([s[0] for s in checks]==[0,1], 'Ambiguous mapping')
        pair = []
        for arm in ('echo_head','echo_tail'):
            j = Layout(asdict(job),arm,report)
            write(out/j.name/'job',asdict(j))
            write(out/j.name/'gate',dict(name=j.name,base=job.name,parents=j.parents,
                  family=row['family'],spec=pin(j.spec()),start=pin(j.initial()),results=checks))
            pair.append(j.name)
        rng.shuffle(pair)
        order.extend(pair)
    write(out/'order.json',{'echo'+str(i//8):order[i:i+8] for i in range(0,len(order),8)})
    print(len(order))


if __name__=='__main__':
    replicate(*map(Path,sys.argv[1:]))
