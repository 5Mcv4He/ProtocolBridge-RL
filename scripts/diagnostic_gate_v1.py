"""Reproduce one diagnostic gate from a trusted freeze or check its sealed jobs."""
import argparse
import json
from pathlib import Path

from environment.ahb_admission_v1 import write_new
from scripts.diagnostic_replay_v1 import replay
from task_families.diagnostics_v1.bank import Grader, read, sha, sources, implementations
from task_families.diagnostics_v1.generate import qualify
from task_families.diagnostics_v1.oracle import witness
from task_families.repair_conditions_v2 import require


def challenges(c,selector):
    # Verify one independent mutation can be hit and missed. Never publish
    # these stimuli or expose reserved observation counts in public feedback.
    if 'depth' in c:
        miss=[[0,0,0]]
        hit=[[1,0,0],[2,0,1<<selector]]
    elif 'base' in c:
        miss=[[c['base'],4]]
        hit=[[c['base']+(1<<selector),4]]
    else:
        r=next(x for x in c['registers'] if x['access']=='rw' and x['write_mask'] & (255<<(8*selector)))
        miss=[[r['address'],0,r['reset']]]
        hit=[[r['address'],1<<selector,r['reset']^0xffffffff]]
    yield 'split','public',witness(c,'isolate')
    yield 'miss','terminal',miss
    yield 'extra','heldout',hit
    yield 'blind','heldout',miss
    if 'depth' in c:
        yield 'minimum','terminal',witness(c,'shortest_exchange')


def gate(freeze,config,secret,work,execute=False):
    plan=read(freeze)
    c=plan['contract']
    require(plan['config_sha256']==sha(config) and plan['reserved_commitment']==sha(secret)
            and plan['sources']==sources(c) and plan['implementations']==implementations(c),
            'Unmatched deployment')
    if execute:
        work.mkdir(parents=True)
    selector=read(secret)['bit']
    jobs=[]
    for name,role,sequence in challenges(c,selector):
        goal='shortest_exchange' if name=='minimum' else 'isolate'
        grader=Grader(c,goal,config,selector)
        file=work/(name+'.json')
        if execute:
            write_new(file,sequence)
            grader.grade(file,work/name,role)
        require(read(file)==sequence,'Changed challenge')
        result=replay(grader,work/name,role,sha(file))
        if role=='heldout':
            result={k:v for k,v in result.items() if k not in
                    ('source_sha256','input_sha256','distinct_signatures','detected')}
        jobs.append(dict(result,challenge=name))
    receipt=dict(plan_sha256=sha(freeze),jobs=jobs)
    qualify(plan,receipt)
    return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('freeze','config','secret','work'):
        p.add_argument(key,type=Path)
    p.add_argument('--execute',action='store_true',help='Launch 4 or 5 serial VCS jobs in a fresh directory')
    p.add_argument('--output',type=Path,required=True)
    args=vars(p.parse_args())
    output=args.pop('output')
    require(not output.exists(),'Receipt exists')
    write_new(output,gate(**args))
