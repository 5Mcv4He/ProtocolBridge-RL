"""Generate discovery controllers and their repair variants."""
from dataclasses import asdict
from functools import lru_cache
from . import flash_wire
from .audio_suite import v, require, fingerprint
from task_families.page_ingress import design as c, verify as check


@lru_cache(maxsize=1)
def inventory():
    return {p.name:p for p in c.targets()}


def describe(p,k):
    require(k in c.FAULTS+('design',),'Unknown start')
    row = dict(task=p.name,kind='page_ingress',spec=fingerprint(p.spec(k)),initial=fingerprint(p.program(k)),
               verifier=v.api.digest(check.identity()),bank=v.sha(flash_wire.ROOT/'flash.json'),origin=k)
    return dict(row,condition=v.api.digest(row))


def allocation(tests=4):
    for j in range(7):
        for i,p in enumerate(inventory().values()):
            s = describe(p,(c.FAULTS+('design',))[(i+j)%7])
            yield dict(**s,trial=f'page-{tests}-{j}-{i}',feedback='category',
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
    want,got = [int(obs[n],2) for n in ('expected','actual')]
    require(obs['check']==('seed' if k=='seed' else 'result') and want!=got,'Missing discrepancy')
    if k in ('header','tail','dual'):
        require((want^got)&(1<<(34 if k=='header' else 33)),'Wrong status bit')
    if k in ('isolation','commit'):
        require((want^got)&0xffffffff,'Missing field violation')
