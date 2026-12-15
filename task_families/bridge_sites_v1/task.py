"""Generate and run only qualified single-site repairs. Preserve the historical tasks."""
from pathlib import Path
import json

from environment import activity_feedback_v1 as adapter
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from .campaign import Grader, replay
from .gate import FAMILY, qualify
from .sites import HOME, ROOT, DIR, TARGETS, SITES, base, description, fixture, quality, read, require, sha

RUNNER = 'task_families.bridge_sites_v1.task'


def receipt(key):
    return HOME/f'site-{key}.json'


def material(key, create=False):
    f = HOME/f'site-{key}-pin2-plan.json'
    history = HOME/f'family-{key}.json'
    design = read(f)
    proof = read(receipt(key))
    require(design['key']==key and proof['plan']==sha(f) and proof['original']==sha(history),
            'Different repair site')
    require(read(FAMILY)['cohorts'][key]['freeze']==sha(quality(key)/'freeze.json')
            and read(FAMILY)['script']==sha(ROOT/'scripts/legacy_family_v3.py'), 'Different legacy sources')
    qualify(design,read(history),proof['jobs'])
    inputs = dict(design['sources'])
    for path in [Path(__file__).resolve(),FAMILY,quality(key)/'freeze.json',history,f,receipt(key),
                 HOME/'window.json',ROOT/'tasks'/base(key)/'spec.md',
                 *(ROOT/'fixtures'/('task'+key)/(n+'.sv') for n in (TARGETS[key][1],'reference'))]:
        inputs[str(path.relative_to(ROOT))] = sha(path)
    meta = dict(task_id=base(key)+'_site_repair_v1',base_task_id=base(key),goal=TARGETS[key][1],
                deliverable='bridge.sv',condition='restricted_repair',gate_sha256=sha(receipt(key)))
    content = {'spec.md':description(key),'task.json':json.dumps(meta,indent=2)+'\n',
               'workspace/bridge.sv':fixture(key)}
    root = ROOT/'tasks'/meta['task_id']
    if create:
        (root/'workspace').mkdir(parents=True)
    for name,s in content.items():
        path = root/name
        if create:
            with path.open('xb') as stream:
                stream.write(s.encode())
        require(path.read_bytes()==s.encode(),'Unexpected starting material')
        inputs[str(path.relative_to(ROOT))] = sha(path)
    return meta,content,inputs,design


def bind(plan):
    key, = [k for k in SITES if base(k)==plan['base_task_id']]
    meta,_,deps,z = material(key)
    trial, = plan['trials']
    require(plan['runtime']==RUNNER and trial['task_id']==meta['task_id'] and plan['goal']==meta['goal']
            and plan['start_condition']==meta['condition'] and plan['feedback']=='category'
            and deps.items()<=plan['source_files'].items() and run_v4.unchanged(plan)
            and sha(plan['legacy_config'])==z['legacy'] and sha(plan['config'])==z['config']
            and sha(plan['selector_file'])==z['selector'],'Different activity or private campaign')
    return Grader(key,Path(plan['snapshot']),plan['config'],plan['legacy_config'],read(plan['selector_file']))


def run(planfile, trial_id, out, sudo_password=None):
    g = bind(read(planfile))
    active = adapter.adapter(run_v4,None,g.goal,'category')
    active.graders = lambda key: (g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
