"""Retain both registered bridge sites, with an explicitly optional final LF."""
from pathlib import Path
import json
import sys

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from research import site_newline_v4 as probe
from research.site_newline_v4 import HOME, ROOT, require, read, sha, sites, isolate
from task_families.bridge_sites_v1 import task as old, campaign, acceptance, pins

RUNNER = 'task_families.bridge_sites_v2.task'
PLAN = HOME/'site-format-plan.json'
SDK = HOME/'site-format-sdk'
FULL = HOME/'site-format-terminal'
KEYS = ('002','003')
PIN = HOME/'newline.json'


def dependencies():
    paths = [Path(__file__).resolve(),probe.PLAN,PIN,HOME/'B/results.json',
             ROOT/'task_families/spmi_scoreboard_v2/profile.py',ROOT/'scripts/bridge_site_exchange_v1.py',
             *[Path(x.__file__).resolve() for x in (campaign,acceptance,old)]]
    return {**probe.dependencies(),**{str(p.relative_to(ROOT)):sha(p) for p in paths}}


def design():
    inputs = list(probe.inputs())
    plan,proof = read(probe.PLAN),read(PIN)
    require(proof['plan']==sha(probe.PLAN) and plan['controls']=={k:v for k,b,v in inputs}
            and plan['parent']==sha(HOME/'B/results.json') and plan['sources']==probe.dependencies()
            and set(proof['jobs'])==set(plan['controls']),'Changed source study')
    selected = {}
    archives = set()
    for name,raw,spec in inputs:
        row = proof['jobs'][name]
        require(row['source']==spec['h'] and row['reward']==spec['expected'] and row['role']=='public'
                and row['checked_edges']==100 and row['compile_exit']==row['simulation_exit']==0
                and row['archive'] not in archives,'Unverified choice')
        archives.add(row['archive'])
        if spec['expected'] and spec['actions']:
            key = spec['key']
            if key not in selected or spec['submitted']:
                selected[key] = spec
    require(set(selected)==set(KEYS),'Missing boundary challenge')
    parents = {k:old.material(k)[0]['gate_sha256'] for k in KEYS}
    return dict(sources=dependencies(),parents=parents,window=sha(HOME/'window.json'),controls=selected,
                max_builds=10,max_simulations=100,model_starts=0,
                scope='Per key take an actual no-LF public pin positive, submitted if available. '
                      'Fresh full campaign. Negative SDK regression on the injected starting expression. '
                      'No historical reward, fallbacks, changes to file bytes or new base identity.')


def fixture(key,reference=False):
    # The deterministic worker submits the defective file, without its final newline.
    text = sites.fixture(key,reference)
    require(text.endswith('\n') and not text.endswith('\n\n'),'Unexpected ending')
    return text[:-1]


def material(key,create=False):
    require(key in KEYS and read(PLAN)==design(),'Unsupported site or changed plan')
    meta,files,deps,original = old.material(key)
    meta.update(task_id=sites.base(key)+'_site_repair_v2',condition='optional_lf',
                gate_sha256=sha(PLAN))
    files['spec.md'] = files['spec.md'].replace('Keep all other bytes intact.',
        'The final newline is optional. Keep all other bytes intact.',1)
    files['workspace/bridge.sv'] = fixture(key)
    files['task.json'] = json.dumps(meta,indent=2)+'\n'
    deps.update(dependencies())
    deps[str(PLAN.relative_to(ROOT))] = sha(PLAN)
    for n,text in files.items():
        f = ROOT/'tasks'/meta['task_id']/n
        if create:
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('xb') as stream:
                stream.write(text.encode())
        require(f.read_bytes()==text.encode(),'Changed repair condition')
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,original


bank,engine,worker = map(isolate,(pins,campaign,acceptance))
bank.accepts = engine.accepts = probe.accepts
bank.dependencies = dependencies
engine.evaluate = bank.evaluate
worker.task = sys.modules[__name__]
worker.fixture = fixture
replay = engine.replay


def bind(z):
    key, = [k for k in KEYS if sites.base(k)==z['base_task_id']]
    meta,_,deps,original = material(key)
    trial, = z['trials']
    require(z['runtime']==RUNNER and trial['task_id']==meta['task_id'] and z['goal']==meta['goal']
            and z['start_condition']==meta['condition'] and z['feedback']=='category'
            and deps.items()<=z['source_files'].items() and run_v4.unchanged(z)
            and sha(z['legacy_config'])==original['legacy'] and sha(z['config'])==original['config']
            and sha(z['selector_file'])==original['selector'],'Wrong runtime')
    return engine.Grader(key,z['snapshot'],z['config'],z['legacy_config'],read(z['selector_file']))


def positive(key,row):
    ref = read(old.HOME/f'family-{key}.json')['jobs']['reference']
    wanted = read(PLAN)['controls'][key]['h']
    job = row['job']
    require(row['plan']==sha(PLAN) and row['key']==key and job['verification_complete']
            and job['reward']==1 and job['evaluation_role']=='terminal'
            and job['handoff']['role']=='terminal' and job['handoff']['checked_edges']==100
            and job['source_sha256']==job['handoff']['source']==job['campaign']['source']==wanted
            and job['compile_calls']==2 and job['campaign']['cases']==ref['cases'] and job['campaign']['checked']>0
            and job['campaign']['cross']==ref['coverage']['required'],'No independent campaign')


def eligible(key):
    meta,_,deps,_ = material(key)
    sdk,proof = [d/(key+'.json') for d in (SDK,FULL)]
    worker.validate(key,meta,read(sdk))
    positive(key,read(proof))
    for f in (sdk,proof):
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,deps


def run(planfile,trial_id,out,sudo_password=None):
    z = read(planfile)
    g = bind(z)
    require(eligible(g.key)[1].items()<=z['source_files'].items(),'Unqualified profile')
    active = feedback.adapter(run_v4,None,g.goal,'category')
    active.graders = lambda k:(g.grade,lambda src,dst:g.grade(src,dst,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
