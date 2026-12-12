"""Bounded production executor using the frozen qualified shared-build method.

Every instance reruns its complete canonical controls. This executor produces
raw evidence, never admission; the host gate independently replays that evidence.
"""
import argparse
import json
import time
from pathlib import Path
from .compare import SOURCES as METHOD_SOURCES, shared, audit_shared
from .materialize import materialize
from task_families.ahb_to_apb_v1.instance_controls import read, save
from task_families.ahb_to_apb_v1.control_bank import sha
ROOT=Path(__file__).resolve().parents[2]
SOURCES=sorted(set(METHOD_SOURCES+['verification_components/ahb_shared_v1/production.py']))


def items(plan,base):
    if set(plan)!={'schema','sources','instances','max_seconds'} or plan['schema']!='ahb-shared-production-plan-v1':
        raise ValueError('Exact production plan required')
    if plan['sources']!={n:sha(ROOT/n) for n in SOURCES} or type(plan['max_seconds'])!=int or not 600<=plan['max_seconds']<=3600:
        raise ValueError('Changed sources or invalid time budget')
    if not isinstance(plan['instances'],list) or not 2<=len(plan['instances'])<=4:
        raise ValueError('Two to four instances required')
    result=[]
    for row in plan['instances']:
        if set(row)!={'package','input','manifest_sha256','input_sha256'}:raise ValueError('Exact instance identity required')
        for key in ('package','input'):
            p=Path(row[key])
            if p.is_absolute() or len(p.parts)!=1 or p.name in ('.','..') or str(p)!=row[key]:raise ValueError('Sibling material paths required')
        package=Path(base)/row['package'];inputfile=Path(base)/row['input']
        if sha(package/'manifest.json')!=row['manifest_sha256'] or sha(inputfile)!=row['input_sha256']:
            raise ValueError('Changed package or input')
        result.append(dict(package=package.resolve(),input=read(inputfile)))
    return result


def run(planfile,configfile,out):
    planfile=Path(planfile).resolve();p=read(planfile);selected=items(p,planfile.parent)
    # Canonical material preflight finishes before any commercial invocation.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:materialize(selected,Path(tmp)/'bank')
    start=time.monotonic();result=shared(selected,read(configfile),out,p['max_seconds'])
    if not result.get('complete'):raise RuntimeError('Incomplete shared control execution')
    checked=audit_shared(selected,out)
    return dict(schema='ahb-shared-production-result-v1',admitted=False,instances=len(selected),
                execution=checked,wall_seconds=time.monotonic()-start)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('plan');p.add_argument('config');p.add_argument('out');a=p.parse_args()
    r=run(a.plan,a.config,a.out);save(Path(a.out)/'production.json',r)
    print(json.dumps(dict(instances=r['instances'],simulations=r['execution']['simulation_count'],admitted=False)))
