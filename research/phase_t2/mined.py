"""Change only the rejection source. Freeze the same 71 substitutions across seeds."""
from pathlib import Path
import sys
from .panel import load,save,grade
from .queue import read,sha,write,plan
from .evaluate import job
from .rubric import record,verdict

def prepare(root,assets):
    original=load(root/'preferences/train.jsonl')
    roll=root/'runs/strict21/model'
    assert sha(roll/'steps.jsonl')==read(roll/'result.json')['log']
    changes=[]
    for g in load(roll/'steps.jsonl'):
        i=g['position']*2
        raw=original[i]
        x=raw['task']
        assert x==load(root/'v2/paired.jsonl')[g['position']]
        wrong=next((y for y in g['candidates']if y['reward']==0),None)
        if wrong is None:continue
        text=wrong['output'].strip()
        v=verdict(x,text,assets/'icarus')
        assert v['reward']==0
        if text==raw['rejected']:continue
        row=record(x,raw['chosen'],raw['positive'],text,v,'strict21_rollout',None)
        row['negative_policy']=g['before']
        original[i]=row
        changes.append(i)
    out=root/'mined'
    out.mkdir()
    save(out/'train.jsonl',original)
    save(out/'valid.jsonl',load(root/'preferences/valid.jsonl'))
    write(out/'receipt.json',dict(changes=changes,parent=sha(root/'preferences/receipt.json'),
          hashes={p.name:sha(p)for p in out.glob('*.jsonl')}))
    print('changed',len(changes))

def schedule(root):
    doc=read(root/'extended.json')
    jobs=[]
    for i in (21,22,23):
        name='mined'+str(i)
        source='pair'+str(i)
        jobs.append(dict(name=name,module='learn',size='15',source=source,deps=[source,'strict21'],seed=i,
                 method='dpo',pool='mined',lr=1e-5,beta=.1,count=192,clip=4.,receipt=sha(root/'mined/receipt.json')))
        jobs.append(job(name))
        doc['repairs'][name]='15'
    plan(root,'mined',jobs)
    write(root/'mined-roster.json',doc)

if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare(*map(Path,sys.argv[2:]))
    else:schedule(Path(sys.argv[2]))
