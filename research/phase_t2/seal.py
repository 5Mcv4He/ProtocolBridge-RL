"""Declare before adaptation ends; bind each eligible policy, then exclusively open it once."""
from pathlib import Path
import sys
from .evaluate import adapter,job
from .queue import read,write,plan,sha
from .experiments import lab

def roster():
    repairs={'base':'15','pilot05':'05','reverse21':'15','clip21':'15'}
    agents=[]
    for i in (21,22,23):
        for arm in ['pair','common','local','mixed','blend','long','t1-neutral-','t1-canonical-',
                    'chosen','dpo','strict','dense']:
            repairs[arm+str(i)]='15'
        agents+=[f'pair{i}']+[f'lab-{arm}{i}' for arm in ['teacher','dpo','terminal','silent','test','evidence']]
    return dict(repairs=repairs,agents=agents)

def seal(root,t1):
    specs=read(root/'roster.json')
    if (root/'extended.json').exists():
        amended=read(root/'extended.json')
        assert specs['agents']==amended['agents'] and specs['repairs'].items()<=amended['repairs'].items()
        specs=amended
    for tag in ('mined-roster','agent-roster'):
        if (root/(tag+'.json')).exists():
            v=read(root/(tag+'.json'))
            assert specs['repairs'].items()<=v['repairs'].items() and set(specs['agents'])<=set(v['agents'])
            specs=v
    jobs=[]
    native=sha(root/'native.jsonl')
    def identity(name):
        p=adapter(root,t1,name)
        return sha(p/'adapters.safetensors')if p else 'base'
    for name,size in specs['repairs'].items():
        jobs.append(job(name,size,'locked',policy=identity(name),native=native))
    for name in specs['agents']:
        jobs.append(lab(root,name,'locked',policy=identity(name)))
    plan(root,'sealed',jobs)

if __name__=='__main__':
    root=Path(sys.argv[1])
    if sys.argv[2]=='declare':write(root/'roster.json',roster())
    else:seal(root,Path(sys.argv[2]))
