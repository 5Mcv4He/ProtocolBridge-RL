"""Recover the single-target AHB recheck and both follow-up selections from original bytes."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse

from . import address, handoff, remainder, interposer
from .coverage import ROOT, digest, read, require

FILES = {
    'handoff': 'f128293ccd5b07e1a09633a84529f7ff366098993e1dd4ea7b5d8fcc39978a3c',
    'lanes': '66f503f7ff4e6dcb89c5469e9f7077fa9d381827dd036a95188e6da0b90c818e',
    'interposer': '944fa6f06f4c0d9ffc231da0e6bd1e9aa2daeabbd558fdd795a9fe926621a37e',
    'setup': '863d952bedf2eb4407420605d9a1a4f4ac4022f90be0ea281bd6b53f3dac311e'
}


def load(name):
    path = ROOT/(name+'.jsonl')
    require(digest(path)==FILES[name],'Changed bridge receipt file')
    return list(read(path))


def verify_source(row, key, source, material):
    tb, vector, _ = material
    require(row['case']==key and all(row[k]==sha256(raw.encode()).hexdigest()
            for k,raw in [('source',source),('bench',tb),('vectors',vector)]),
            'Source or monitor mismatch')


def follow_up(combined, records, lanes, setup):
    tasks = remainder.jobs(combined,records)
    tests = ((c,k,label,s,x) for c,k,label,s in tasks for x in (0,1))
    original = {r['case']:r['original'] for r in remainder.selected(records)}
    verdicts = Counter()
    for (c,key,label,src,x),row in zip(tests,lanes,strict=True):
        inputs = remainder.transfer(c,x)
        verify_source(row,key,src,inputs)
        require((row['kind'],row['unknown'],row['task'])==(label,x,c['task_id']),'Wrong lane probe')
        result = row['observation']
        if result['status']=='pass':
            require(result['observations']==inputs[2] and not (label=='leak' and x),
                    'Missing lane activity or undetected control')
        else:
            require(label!='reference' and x and result['status']=='counterexample' and
                    result['index']==0 and result['check']=='write' and
                    result['actual']=='xxxxxxf4' and result['expected']=='b7810df4',
                    'Wrong lane witness')
        if label=='submission':
            verdicts[x,original[key],result['status']] += 1
    patterns = Counter()
    for (c,key,src),row in zip(address.jobs(combined,records),setup,strict=True):
        verify_source(row,key,src,address.material(c))
        values = address.patterns(c,row['pins'])
        require(row['patterns']==values,'Different address diagnosis')
        if '-' not in key:
            require(values==[key],'Misdirected address challenge')
        else:
            patterns[key.split('-')[0],tuple(values)] += 1
    return verdicts,patterns


def retest(combined):
    counts = Counter()
    jobs = interposer.jobs(combined,load('setup'))
    for (c,key,src),row in zip(jobs,load('interposer'),strict=True):
        proof = row['industrial']
        require(key==row['case'] and proof['source']==sha256(src.encode()).hexdigest()
                and proof['compile']['exit']==0,'Changed interposer source')
        results = []
        for mode in handoff.MODES:
            tb,vectors,_ = interposer.material(c,mode)
            run = proof[mode]
            obs = run['observation']
            require(run['exit']==0 and sha256(tb.encode()).hexdigest()==proof['bench']
                    and sha256(vectors.encode()).hexdigest()==run['vectors']
                    and obs['status'] in ('pass','counterexample'),'Changed retest')
            results.append(obs.get('check',obs['status']))
        if '-' not in key:
            require(set(results)==({'pass'} if key=='undo_offset' else {'address'}),
                    'Undetected double translation or faulty compensation')
        else:
            counts[key.split('-')[0],results[0],set(results)=={'pass'}] += 1
    return counts


def audit(combined, simulate=False, prefix=None):
    records = load('handoff')
    paired = handoff.check(records,combined)
    if simulate:
        for r,t in zip(records,handoff.run(combined,prefix),strict=True):
            require(r['case']==t['case'] and r['observations']==t['observations'],
                    'Different open replay including timeout classification')
    verdicts,patterns = follow_up(combined,records,load('lanes'),load('setup'))
    return paired,verdicts,patterns,retest(combined)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('combined',type=Path)
    cli.add_argument('--simulate',action='store_true')
    cli.add_argument('--prefix',type=Path)
    a = cli.parse_args()
    for table in audit(a.combined,a.simulate,a.prefix):
        print(table)
