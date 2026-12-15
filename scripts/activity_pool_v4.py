"""Query qualified engineering activities with versioned feedback and syntax alternatives."""
import argparse
import json
from pathlib import Path

from scripts import activity_profiles_v4 as profiles
from scripts import bridge_site_exchange_v1 as site_export
from scripts import native_exchange_nested_v1 as nested
from task_families.io_timing_v1 import task as timing
from task_families.diagnostics_v3.pool import read, require, sha


def entries(compact=False):
    for row in profiles.catalog(compact=compact):
        options = []
        for name,(engine,base,file) in profiles.PROFILES.items():
            proof = profiles.HOME/file
            if base.RUNNER==row['runtime'] and proof.exists():
                if engine is profiles.profile:
                    engine.qualify(engine.plan(),read(proof)['jobs'])
                else:
                    require(read(proof)['observer']==sha(engine.__file__),'Unverified feedback')
                options.append(dict(runtime=name,qualification=sha(proof)))
        yield dict(row,alternatives=options)
    if timing.SDK.exists():
        meta,_,_,_ = timing.eligible()
        yield dict(domain='timing',task_id=timing.TASK,base=timing.BASE,goal=timing.GOAL,
                   start=meta['condition'],status='qualified',gate=meta['gate_sha256'],
                   file=meta['deliverable'],objective_group=timing.GOAL,alternatives=[],
                   required_faults=['hold_sign','port_binding','setup','arrival'],
                   runtime=timing.RUNNER,verification='dc_pt_path_delta')


def catalog(domain=None,base=None,goal=None,fault=None,verification=None,start=None,compact=False):
    for row in entries(compact):
        if all(value is None or row[key]==value for key,value in
               zip(('domain','base','goal','verification','start'),(domain,base,goal,verification,start))) and (
                not fault or fault in row['required_faults']):
            yield row


def _resolve(plan,rows):
    if plan['runtime']!=timing.RUNNER:
        return profiles._resolve(plan,rows)
    trial, = plan['trials']
    row, = [r for r in rows if r['runtime']==timing.RUNNER and trial['task_id']==r['task_id']]
    require(row['gate']==sha(timing.PROOF),'Unqualified delivery')
    timing.bind(plan)
    return timing,trial['trial_id']


def run(path,out,sudo_password=None):
    engine,eid = _resolve(read(path),catalog())
    return engine.run(path,eid,out,sudo_password)


def review(root):
    root = Path(root)
    plan = read(root/'freeze.json')
    if plan['runtime']==timing.RUNNER:
        return profiles.replay(root,plan,timing)
    return profiles.review(root)


def deliver(root,out):
    path = root/'freeze.json'
    engine,eid = _resolve(read(path),catalog())
    require(root.name==eid,'Mismatched trial')
    if engine in (profiles.prior.activity_feedback_v1,profiles.prior.prior.uart):
        return profiles.prior.deliver(root,out)
    review(root)
    exporter = site_export if engine is profiles.prior.sites else nested
    return exporter.export(path,root.parent,out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('domain','base','goal','fault','verification','start'):
        parser.add_argument('--'+key)
    parser.add_argument('--compact',action='store_true')
    for item in catalog(**vars(parser.parse_args())):
        print(json.dumps(item))
