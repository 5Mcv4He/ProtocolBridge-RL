"""Independent transcript and cost reconciliation for complete calibration rounds."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from research.phase_iv6 import baseline,stability
from research.phase_iv6.coverage import read,digest,require,freeze
from research.phase_iv.audio_suite import v
from .channels import PATHS

DATA = Path('experiments/phase-v')


def schedule(bank,n):
    pairs = list(bank.catalog())
    require(len({i['config'] for i,s,p in pairs})==len(pairs),'Repeated condition')
    first = {'paths':('stored','rotate'),'services':('eight_n_one','posted')}[bank.stem]
    faulty = bank.engine.design.STARTS[2]
    pilot = [(i,s) for i,s,p in pairs if p.mode in first and
             s['origin']==(faulty if p.observer else 'design')]
    require(len(pilot)==4,'Pilot composition changed')
    for wave in range(1,n+1):
        rest = [(i,s) for i,s,p in pairs if wave!=1 or (i,s) not in pilot]
        if wave==1:
            key = bank.stem+'-pilot'
            yield key,[(i,dict(s,trial=f'{key}-{j:02}')) for j,(i,s) in enumerate(pilot)]
        key = f'{bank.stem}-cal{wave}'
        ordered = sorted(rest,key=lambda row:v.api.digest([wave,row[0]]))
        group = [(i,dict(s,trial=f'{key}-{j:02}')) for j,(i,s) in enumerate(ordered)]
        for offset in range(0,len(group),12):
            yield f'{key}-part{offset//12}',group[offset:offset+12]


def calibration(bank,n,folder,index,pin,seen):
    require(digest(index)==pin,'Changed experiment index')
    rows,batches = [],[]
    for (key,pairs),ref in zip(schedule(bank,n),read(index),strict=True):
        require(key==ref['batch'],'Wrong calibration window')
        batch,counts = baseline.verify_batch(folder,ref,pairs,seen)
        require(all(r['reviewed'] and not r['public_gap'] for r in batch),'Incomplete trace')
        rows.extend(dict(r,window=key) for r in batch)
        batches.append(dict(batch=key,**counts))
    require(Counter(x['config'] for x in rows)=={i['config']:n for i,s,p in bank.catalog()},
            'Missing or duplicate repetitions')
    return rows,batches


def group(rows,key):
    parts = defaultdict(list)
    for r in rows:
        parts[r[key]].append(r)
    return {k:stability.rates(g) for k,g in parts.items()}


def report(rows,batches):
    total = stability.rates(rows)
    require(total['records']==sum(b['launches'] for b in batches) and
            total['submitted']==total['binary']+total['submitted_null'] and
            total['records']==total['binary']+total['null'] and
            total['binary']==total['success']+total['failed'],'Denominator mismatch')
    return dict(total=total,repeats=stability.repeats(rows),batches=batches,
                by={k:group(rows,k) for k in ('family','task','activity','origin','config')})


def export(bank,n,folder,index,pin,out):
    rows,batches = calibration(bank,n,folder,index,pin,set())
    results = report(rows,batches)
    out.mkdir(parents=True)
    ledger = freeze(out/'ledger.jsonl',rows)
    return freeze(out/'report.jsonl',[dict(results,ledger=ledger,index=pin)])


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--root',type=Path,default=DATA/'calibration')
    a = p.parse_args()
    print(export(PATHS,1,a.root,a.root/'paths-4.jsonl',
                 '89f9f688f9ca83cdab8b08b302a035e1c9e85a9d91ea9b9aba0b16aad404d937',a.out))
