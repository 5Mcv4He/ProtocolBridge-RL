"""Generate RTL designs, single repairs and joint scan/host repairs."""
from dataclasses import asdict
from functools import lru_cache
from . import scan_wire
from .audio_suite import v, require, fingerprint
from task_families.scan_shadow import design as c, verify as check


@lru_cache(maxsize=1)
def inventory():
    return {p.name:p for p in c.targets()}


def describe(p,k):
    require(k in c.FAULTS+('design',),'Unknown start')
    row = dict(task=p.name,kind='scan_shadow',spec=fingerprint(p.spec(k)),initial=fingerprint(p.program(k)),
               verifier=v.api.digest(check.identity()),bank=v.sha(scan_wire.ROOT/'scan.json'),origin=k)
    return dict(row,condition=v.api.digest(row))


def allocation(tests=4):
    for j in range(7):
        for i,p in enumerate(inventory().values()):
            s = describe(p,(c.FAULTS+('design',))[(i+j)%7])
            yield dict(**s,trial=f'scan-{tests}-{j}-{i}',feedback='category',
                       limits=asdict(v.Limits(tests,False)),arm=f'T{tests}')


def materialize(slot,root,prefix=None):
    p = inventory()[slot['task']]
    k = slot['origin']
    require(describe(p,k).items()<=slot.items(),'Stale source')
    root.mkdir(parents=True,exist_ok=True)
    files = {key:root/key for key in ('spec.md','target.sv')}
    for key,text in [('spec.md',p.spec(k)),('target.sv',p.program(k))]:
        if not files[key].exists():
            files[key].write_bytes(text.encode())
        require(files[key].read_bytes()==text.encode(),'Changed public material')
    return dict(task_id=p.name,deliverable='target.sv'),files,check.Grader(p,prefix),check.Grader.replay


def cause(p,k,r):
    obs = r['observation']
    require(r['reward']==int(k in c.LEGAL),'Control accepted incorrectly')
    if k in c.LEGAL:
        require(obs['status']=='pass','Did not finish')
        return
    require(obs['status']=='counterexample','No observable challenge')
    pins = list(check.steps.schedule(r['evaluation_role']))[obs['index']]
    rst,compact,phase,op,_,_,_,write,_bank,_data = pins
    require(not rst,'Reset instead of fault')
    if k=='early':
        require(compact and phase in (1,2) and op in (1,2,3),'Misplaced operation')
    else:
        require(obs['check']=='registers' and op==3 and (phase==2 or not compact)
                and (k!='collision' or write),'Wrong update')
