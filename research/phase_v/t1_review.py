"""Read the public T1 case tables from one immutable commit without checking it out."""
import csv
from collections import Counter
from io import StringIO
from pathlib import Path
import subprocess
import sys

from research.phase_iv6.coverage import freeze,require

REV = '97aefd8c10475c7baac41b3d56fedeaf07d3ae09'


def records(name):
    raw = subprocess.check_output(['git','show',REV+':experiments/phase-t1/'+name+'.csv'])
    return list(csv.DictReader(StringIO(raw.decode())))


def reconstruct():
    diagnostic = records('shortcut')[:60]
    require([int(x['i']) for x in diagnostic]==list(range(60)),'Unexpected development order')
    yield dict(rev=REV,development=len(diagnostic),hits=sum(x['reward']=='1' for x in diagnostic),
               repairs=sum(x['level']!='G4' for x in diagnostic),
               singleton=sum(x['compatible']=='1' for x in diagnostic if x['level']!='G4'))
    f,b = records('cases-final'),records('cases-blocked')
    for scheme in ('canonical','neutral'):
        for seed in (21,22,23):
            tag = f'-r2-{scheme}-{seed}'
            original = {}
            for r in f:
                if r['run']=='f'+tag:
                    original.setdefault((r['obj'],r['contract']),r)
            seen = set()
            for r in b:
                if r['run']!='b'+tag or r['level'] not in ('G1','G3'):
                    continue
                k = r['obj'],r['contract']
                require(k not in seen and k in original,'Changed matched panel')
                seen.add(k)
                yield dict(scheme=scheme,seed=seed,object=k[0],contract=k[1],
                           original=original[k]['reward']=='1',shared=r['reward']=='1')
            require(len(seen)==60,'Missing matched cases')


def summary(rows):
    for scheme in ('canonical','neutral'):
        group = [r for r in rows if r.get('scheme')==scheme]
        seen = Counter((r['object'],r['contract']) for r in group if r['shared'] and r['original'])
        require(len(group)==180 and all(len({(x['object'],x['contract']) for x in group
                if x['seed']==s})==60 for s in (21,22,23)) and
                len({(x['object'],x['contract']) for x in group})==60,'Panel drift')
        yield dict(scheme=scheme,n=len(group),original=sum(x['original'] for x in group),
                   shared=sum(x['shared'] for x in group),both=sum(seen.values()),
                   stable=sum(v==3 for v in seen.values()),
                   by_object=Counter(k for k,c in seen.elements()))


if __name__=='__main__':
    rows = list(reconstruct())
    print(freeze(Path(sys.argv[1]),[rows[0],*summary(rows)]))
