"""Discover source-checked activities. Private deployment qualification remains mandatory."""
import argparse
import json

from research.diagnostic_separation_v1 import challenge
from scripts.activity_replay_v2 import review
from scripts.native_exchange import export
from task_families.diagnostics_v2 import pool
from task_families.diagnostics_v2.batch import HOME, ROOT, read, require, sha
from verification_resources.uart_active_v1 import task as uart


def separation():
    path=HOME/'separation-plan.json'
    design=read(path)
    proof=read(HOME/'separation.json')
    require(design['source']==sha(ROOT/'research/diagnostic_separation_v1.py')
            and sha(path)==proof['plan_sha256'],'Separation rules changed')
    for k,z in design['contracts'].items():
        c=read(HOME/'gates'/(k+'-plan.json'))['contract']
        require(z==challenge(c),'Changed separation witness')
        if 'rows' in z:
            jobs=[r for r in proof['jobs'] if r['base']==k]
            require([(j['goal'],j['reward']) for j in jobs]==[('detect',1),('isolate',0)]
                    and jobs[0]['input_sha256']==jobs[1]['input_sha256']
                    and jobs[0]['source_sha256']==jobs[1]['source_sha256']
                    and jobs[0]['evidence_sha256']!=jobs[1]['evidence_sha256']
                    and all(j['compile_exit']==j['simulation_exit']==0 and j['verification_complete']
                            and j['detected']>=j['distinct_signatures'] for j in jobs),'Missing collision')
    return design['contracts']


def catalog(domain=None,base=None,goal=None,fault=None,verification=None,compact=False):
    overlaps=separation()
    seen=set()
    for row in pool.query(domain,base,goal,fault,'qualified'):
        k=row['base']
        activity=row['goal']
        if overlaps.get(k,{}).get('status')=='same_predicate':
            activity='detect_or_isolate'
        if compact and (k,activity) in seen:
            continue
        seen.add((k,activity))
        if verification in (None,'pin_trace'):
            yield dict(row,objective_group=activity,verification='pin_trace',file='tests.json')
    faults=['stuck_msb','swap_edges','lost_repeat','falling_msb']
    if (domain in (None,'uart') and base in (None,uart.TASK) and goal in (None,uart.GOAL)
            and verification in (None,'vip_sva') and (not fault or fault in faults)):
        meta,files,_,_=uart.material()
        for n,v in files.items():
            require((ROOT/'tasks'/uart.TASK/n).read_bytes()==v.encode(),'Wrong UART package')
        yield dict(domain='uart',task_id=uart.TASK,base=uart.TASK,goal=uart.GOAL,
                   status='qualified',gate=meta['gate_sha256'],file=meta['deliverable'],
                   objective_group=uart.GOAL,required_faults=faults,runtime=uart.RUNNER,verification='vip_sva')


def resolve_plan(path):
    """Accept a trusted, one-trial, frozen native plan only. Never import user-provided code."""
    from environment import activity_feedback_v1
    z=read(path)
    trial,=z['trials']
    row,=catalog(base=z['base_task_id'],goal=z['goal'])
    require(row['task_id']==trial['task_id'] and z['runtime']==row['runtime'],'Wrong runtime')
    engine={x.RUNNER:x for x in (pool,activity_feedback_v1,uart)}[row['runtime']]
    engine.bind(z)
    return engine,trial['trial_id']


def run(path,out,sudo_password=None):
    engine,eid=resolve_plan(path)
    return engine.run(path,eid,out,sudo_password)


def deliver(episode,out):
    path=episode/'freeze.json'
    _,eid=resolve_plan(path)
    require(eid==episode.name,'Unexpected episode directory')
    review(episode)
    return export(path,episode.parent,out)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('domain','base','goal','fault','verification'):
        parser.add_argument('--'+key)
    parser.add_argument('--compact',action='store_true',help='Suppress within-object proven equivalent objectives')
    for item in catalog(**vars(parser.parse_args())):
        print(json.dumps(item))
