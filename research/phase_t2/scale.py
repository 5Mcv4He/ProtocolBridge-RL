"""Optional matched 3B follow-up. Separate from the locked 1.5B roster."""
from pathlib import Path
from .queue import fit,plan,read,write,sha
from .evaluate import job

def schedule(root):
    jobs=[]
    for arm,name in [('paired','pair3B'),('../extra/null','null3B')]:
        jobs.extend([fit(root,name,arm,size='3'),job(name,'3')])
    plan(root,'scale',jobs)
    p=read(root/'plans/scale.json')
    data=root/'extra/null.jsonl'
    p['pins'][str(data)]=sha(data)
    write(root/'plans/scale-pinned.json',p)

if __name__=='__main__':
    import sys
    schedule(Path(sys.argv[1]))
