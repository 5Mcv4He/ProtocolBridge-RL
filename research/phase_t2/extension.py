"""Exploratory controls written before the first common/mixed results were read."""
import sys
from pathlib import Path
from .queue import plan,fit,read,write,sha
from .panel import load,save
from .evaluate import job

def create(root):
    extra=root/'extra'
    extra.mkdir()
    # Each four-row block per behavior has equal exposure to the other two-pass arms.
    train=load(root/'v2/train.jsonl')
    rows=[x for x in train if x['form'] in ('paired','foreign','common','local')]
    assert len(rows)==384
    save(extra/'blend.jsonl',rows)
    jobs=[]
    for seed in (21,22,23):
        for arm,count in [('paired',3),('../extra/blend',1)]:
            name=('long'if count==3 else 'blend')+str(seed)
            jobs.extend([fit(root,name,arm,seed,epochs=count),job(name)])
    plan(root,'extension',jobs)
    f=root/'plans/extension.json'
    v=read(f)
    v['pins'][str(extra/'blend.jsonl')]=sha(extra/'blend.jsonl')
    write(root/'plans/extension-pinned.json',v)
    plan(root,'large',[fit(root,'pair3B','paired',size='3'),job('pair3B','3')])

if __name__=='__main__':create(Path(sys.argv[1]))
