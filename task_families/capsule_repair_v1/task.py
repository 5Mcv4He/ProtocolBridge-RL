"""Derive a restricted repair from a manifest, full controls and an expression matrix."""
from hashlib import sha256
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from . import pins
from .pins import PLAN, HOME, ROOT, full, require, sha, read
from .grade import Grader, replay

RUNNER = 'task_families.capsule_repair_v1.task'
FAMILY = HOME/'repair-sdk-plan.json'
GATES = HOME/'repair-gates'
SDK = HOME/'repair-sdk'


def sources():
    files = [Path(__file__).resolve().with_name(name+'.py') for name in ('task','acceptance','grade','pins')]
    files += [ROOT/s for s in ('task_families/bridge_sites_v1/campaign.py',
                              'task_families/bridge_sites_v1/acceptance.py',
                              'scripts/bridge_site_exchange_v1.py','scripts/check_native_replay_v4.py')]
    return {str(f.relative_to(ROOT)):sha(f) for f in files+[PLAN,full.PLAN,HOME/'window.json']}


def plan():
    return dict(sources=sources(), scope='One submission regression per qualified capsule. Public failure, '
                'passing repair, then submit the original fault. Independent terminal fail required. '
                'A separate positive terminal challenge runs for each distinct suite shape before opening it.',
                challenges=[z['task'] for z in read(full.PLAN)['cohorts']], max_sdk_builds=21,
                positive_indices=[0,3,6],max_positive_builds=6,max_positive_simulations=78,
                model_inference_requests=0)


def controls(key):
    design = read(PLAN)
    require(plan()==read(FAMILY) and all(sha(ROOT/k)==v for k,v in design['sources'].items()),
            'Source drift')
    info = design['objects'][key]
    shape, = [s for s in read(full.PLAN)['cohorts'] if s['task']==key]
    jobs = pins.DEST/(key+'.json')
    pins.verify(info,read(jobs))
    good,bad = [HOME/'campaigns'/(key+'-'+k+'.json') for k in shape['controls']]
    a,b = read(good),read(bad)
    require(a['cases']==shape['count'] and a['category']=='pass' and a['reward']==1 and a['checks']>0
            and a['bins']>0 and a['suite']==b['suite'] and a['archive']!=b['archive'] and b['reward']==0
            and b['category']==('transaction_functional_error' if shape['key']=='002' else 'protocol_timing_error')
            and 0<b['cases']<=a['cases'] and b['failed_case'],'Incomplete campaign')
    for j,control,r in zip(info['jobs'],shape['controls'],(a,b)):
        require(r['role']=='capsule' and r['manifest']==info['manifest']==shape['manifest']
                and r['source']==j['source'] and r['task']==key and r['control']==control
                and r['plan']==sha(full.PLAN),'Unbound campaign')
    deps = dict(design['sources'],**sources())
    for f in [FAMILY,jobs,good,bad]:
        deps[str(f.relative_to(ROOT))] = sha(f)
    return info,shape,deps


def describe(spec,bad):
    opts = pins.variant(spec,bad)
    anchor = list(opts)[1]
    site = 'read data selection' if 'windows' in spec else 'address occupancy update'
    choices = ', '.join('`'+v+'`' for v in sorted(opts))
    return f"""# Repair the {site}

Replace only `{anchor}` in the supplied bridge. Use one expression
exactly as written, without surrounding spaces. The final newline is
optional. Preserve every other byte, and submit the entire `bridge.sv`.

{choices}

The public test exercises the affected interface pins. A successful
terminal submission must also pass the original full suite. Separate
evaluation varies APB wait timing on the same pins. The original design
requirements below apply to the complete bridge.

"""


def create(package):
    spec,opts = pins.variants(package)
    key = spec['key']
    info,shape,_ = controls(key)
    require(info['spec']==spec and shape==full.description(package),'Different package')
    path = package/'tasks'/key/'spec.md'
    raw = list(opts.values())[1]
    gate = dict(base=key,manifest=info['manifest'],parent_spec=sha(path),initial=sha256(raw).hexdigest(),
                family=sha(FAMILY),pins=sha(pins.DEST/(key+'.json')),
                spec=sha256(describe(spec,raw.decode()).encode()+path.read_bytes()).hexdigest())
    return gate,raw,path.read_bytes()


def material(key,package=None):
    info,shape,deps = controls(key)
    spec = info['spec']
    gate = GATES/(key+'.json')
    folder = ROOT/'tasks'/(key+'_repair')
    if package is not None:
        row,raw,base = create(package)
        pins.write_new(gate,row)
    row = read(gate)
    if package is None:
        raw = (folder/'workspace/bridge.sv').read_bytes()
        prefix = describe(spec,raw.decode()).encode()
        base = (folder/'spec.md').read_bytes()[len(prefix):]
    opts = pins.variant(spec,raw.decode())
    require(row['family']==sha(FAMILY) and row['base']==key and row['manifest']==info['manifest']
            and row['pins']==sha(pins.DEST/(key+'.json')) and row['initial']==sha256(raw).hexdigest()
            and row['parent_spec']==sha256(base).hexdigest() and len(opts)*3==len(info['jobs'])
            and all(sha256(b).hexdigest()==j['source'] for b,j in zip(opts.values(),info['jobs'])),
            'Different repair origin')
    meta = dict(task_id=folder.name,base_task_id=key,goal=spec['negative'],deliverable='bridge.sv',
                condition='capsule_site',gate_sha256=sha(gate))
    files = {'spec.md':describe(spec,raw.decode())+base.decode(),'workspace/bridge.sv':raw.decode(),
             'task.json':json.dumps(meta,indent=2)+'\n'}
    require(row['spec']==sha256(files['spec.md'].encode()).hexdigest(),'Edited contract')
    deps[str(gate.relative_to(ROOT))] = sha(gate)
    for name,text in files.items():
        f = folder/name
        if package is not None:
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('xb') as stream:
                stream.write(text.encode())
        require(f.read_bytes()==text.encode(),'Changed task')
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,shape


def bind(plan):
    key = plan['base_task_id']
    meta,files,deps,shape = material(key)
    package = Path(plan['capsule'])
    trial, = plan['trials']
    require(plan['runtime']==RUNNER and trial['task_id']==meta['task_id'] and plan['feedback']=='category'
            and plan['goal']==meta['goal'] and plan['start_condition']==meta['condition']
            and deps.items()<=plan['source_files'].items() and run_v4.unchanged(plan)
            and shape==full.description(package) and create(package)[0]==read(GATES/(key+'.json')),
            'Wrong repair contract')
    return Grader(package,plan['legacy_config'],plan['config'],plan['capsule_seeds'],plan['selector_file'])


def run(planfile,trial_id,out,sudo_password=None):
    from .acceptance import eligible
    z = read(planfile)
    _,deps = eligible(z['base_task_id'])
    require(deps.items()<=z['source_files'].items(),'Missing runtime qualification')
    g = bind(z)
    active = feedback.adapter(run_v4,None,g.goal,'category')
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
