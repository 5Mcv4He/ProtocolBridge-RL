"""Separate AW-then-W and W-then-AW deadlock using only the public write contract."""
import argparse
from collections import Counter
import json
from pathlib import Path

from . import rebuild_router as rebuild, challenges as bank
from .exchange import v,require,fingerprint
from .receiver import ROOT

router = rebuild.router


def drive(table,first):
    require(first in ('aw','w'),'Unknown order')
    header = router.aperture.material(table)[0].split('initial begin')[0]
    body = Path(__file__).with_suffix('.sv').read_text()
    body = router.once(body,'BASE_ADDR',f"32'h{table[0][0]:08x}")
    body = body.replace('ADDRESS_FIRST',str(int(first=='aw')))
    left,right = header.split('localparam integer N=')
    return left+'localparam integer N=3;'+right.split(';',1)[1]+body,'',3


def lock(reference,channel):
    require(channel in ('aw','w'),'Unknown channel')
    stored = 'ah' if channel=='aw' else 'wh'
    token = f's_{channel}ready = rst_n && state==IDLE && !{stored};'
    return router.once(reference,token,token[:-1]+(' && !wh;' if channel=='aw' else ' && !ah;'))


def interventions(submitted):
    """These are post-hoc experiments, never replacements for the model's work."""
    for channels in [('aw',),('w',),('aw','w')]:
        src = submitted
        for k in channels:
            suffix = 'aw_have' if k=='aw' else 'w_have'
            token = '(state == ST_IDLE) && !'+suffix+';'
            src = router.once(src,token,'(state == ST_IDLE || state == ST_WAITH) && !'+suffix+';')
        yield 'allow_'+'_'.join(channels),src
    yield 'stay_idle',router.once(submitted,'state <= ST_WAITH;', 'state <= ST_IDLE;')


def jobs(packages,public=ROOT/'router-repair'):
    from . import routing_study
    trials = {s['task']:s for s in routing_study.allocation()}
    for _,c,p in rebuild.recipes():
        task = c['task_id']
        package = rebuild.checked(packages/task/'package',task,p)
        refs = {name:(package/f'fixtures/task002/{name}.sv').read_text() for name in router.half_reset.LEGAL}
        slot = trials[task]
        d = v.read(public/(slot['trial']+'.json'))
        require(d['slot']==slot and d['audit']['source']==fingerprint(d['submission'])
                and d['terminal']['source_sha256']==d['audit']['source'],'Wrong public file')
        sources = dict(refs,submission=d['submission'])
        for k in ('aw','w'):
            sources['block_'+k] = lock(sources['reference'],k)
        if slot['trial']=='guarded-repair-4':
            require(d['terminal']['reward']==0,'Expected real failure')
            sources.update(interventions(sources['submission']))
        for first in ('aw','w'):
            drive_set = drive(p['table'],first)
            for label,src in sources.items():
                router.aperture.check(src)
                yield dict(task=task,variant=label,first=first,source=fingerprint(src),
                           bench=fingerprint(drive_set[0]),vectors=fingerprint(drive_set[1]),
                           trial=slot['trial']),src,drive_set


def check(entry,r):
    require(entry.items()<=r.items(),'Wrong experiment')
    second = 'w' if entry['first']=='aw' else 'aw'
    vname = entry['variant']
    stalls = vname=='block_'+second or (entry['trial']=='guarded-repair-4' and
                                        vname in ('submission','allow_'+entry['first']))
    expected = (dict(status='counterexample',check=second+'_wait',index=0,
                     expected='00000001',actual='00000000') if stalls
                else dict(status='pass',observations=3))
    require(bank.observation(r)==expected,'Unexpected request behavior')
    return 'blocked_'+second if stalls else 'accepted'


def review(packages,records):
    counts = Counter()
    for (ref,_,_),z in zip(jobs(packages),records,strict=True):
        require(min(z['compile_s'],z['simulation_s'])>0,'Missing simulation')
        counts[check(ref,z)] += 1
    require(sum(counts.values())==58,'Wrong matrix')
    return counts


if __name__=='__main__':
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('packages',type=Path)
    cmd.add_argument('--simulate',action='store_true')
    cmd.add_argument('--prefix',type=Path)
    args = cmd.parse_args()
    if args.simulate:
        for ref,src,test in jobs(args.packages):
            rec = dict(ref,**bank.edge.simulate(args.prefix,test,src))
            print(json.dumps(rec,sort_keys=True),flush=True)
            check(ref,rec)
    else:
        print(review(args.packages,bank.records('write-gap.jsonl')))
