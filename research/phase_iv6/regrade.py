"""Regrade the actual public files in a fresh work area without invoking the model."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from . import baseline,edges,uart,panel
from .coverage import ROOT,read,digest,require,freeze

INDEX = 'f1f038721286e5ce8c70c22b2ad3a692c75340038525f2c46fdfa644a68b48a2'


def trials():
    path = ROOT/'windows'
    index = path/'complete.jsonl'
    require(digest(index)==INDEX,'Changed release')
    schedule = list(baseline.windows(list(baseline.enrollment())))
    seen = set()
    for item,(name,cells) in zip(read(index),schedule,strict=True):
        require(name==item['batch'],'Wrong order')
        rows,_ = baseline.verify_batch(path,item,cells,seen)
        for (task,slot),r,d in zip(cells,rows,read(path/name/'records.jsonl'),strict=True):
            if r['submitted']:
                yield name.split('-')[1],task,slot,r,d['submission']


def regrade(prefix):
    for label,task,slot,r,src in trials():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root/task['file']
            file.write_bytes(src.encode())
            sha = digest(file)
            require(sha==r['source'],'Changed submission')
            if label=='std':
                verdict = panel.evaluate(task,file,root/'check',prefix)
            else:
                adapter = uart if label=='uart' else edges
                _,_,g,replay = adapter.materialize(slot,root/'inputs',prefix)
                dst = root/'terminal'
                verdict = g.grade(file,dst,'terminal')
                require(verdict==replay(g,dst,'terminal',sha) and digest(file)==sha,'Unstable trial')
            require(all(verdict[k]==r[k] for k in ('reward','category')),'Fresh verdict disagrees '+slot['trial'])
            yield dict(trial=slot['trial'],track=label,config=r['config'],source=sha,
                       reward=r['reward'],category=r['category'])


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',type=Path)
    a = p.parse_args()
    records = list(regrade(a.prefix))
    print(Counter((x['track'],x['reward']) for x in records),freeze(a.out,records))
