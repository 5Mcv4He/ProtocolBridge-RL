"""Derive test-strengthening conditions from a qualified, runnable weak plan."""
import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from environment.native_tools import run_v3
from task_families.repair_conditions_v2 import ROOT, read, require, sha

GATE = ROOT/'experiments/verification-resources-v1/stimulus-quality.json'
EXPECTED = {'mapping':'insufficient_detection','timing':'missing_activity'}


def derive(mode):
    task = 'x2p_stimulus_'+mode+'_v1'
    q = read(GATE)
    require(q['accepted'] and all(sha(ROOT/n)==h for n,h in q['source_files'].items()), 'Gate drift')
    checks = [c for c in q['checks'] if c['task_id']==task]
    require(all(c['accepted'] for c in checks), 'Unaccepted control')
    for phase in ('public','terminal','evaluation'):
        good, = [c['result'] for c in checks if c['control']=='good_'+mode and c['phase']==phase]
        require(good['reward']==1 and good['verification_complete'], 'No positive witness')
    weak, = [c['result'] for c in checks if c['control']=='weak' and c['phase']=='terminal']
    initial = ROOT/'fixtures/stimulus/weak.json'
    ref = weak['controls'][0]
    require(ref['control']=='reference' and ref['reward']==1 and ref['verification_complete']
            and ref['checked']==len(read(initial)['transactions'])>0 and weak['source_sha256']==sha(initial)
            and weak['category']==EXPECTED[mode] and weak['reward']==0, 'No witnessed weak test')
    if mode=='mapping':
        require(any(c['control']!='reference' and c['reward']==1 for c in weak['controls']),
                'Need a genuine escaped defect')
    spec = ROOT/'tasks'/task/'spec.md'
    meta = dict(task_id='rc2_stimulus_'+mode+'_v1',base_task_id=task,condition='stimulus-extension-v2',
                initial_sha256=sha(initial),base_qualification_sha256=sha(GATE),deliverable='stimulus.json',
                origin='weak_plan_control',witness=weak['category'],base_spec_sha256=sha(spec))
    text = spec.read_text().rstrip()+'\n\n## 起点与交付\n\n已有事务表可以在合法桥上运行，但尚未满足本题全部要求。请补强测试，可以重写整个事务表。所有活动要求与检错判据保持不变。\n'
    return meta,text,initial.read_bytes()


def materialize(mode):
    meta,text,data = derive(mode)
    folder = ROOT/'tasks'/meta['task_id']
    (folder/'workspace').mkdir(exist_ok=False,parents=True)
    (folder/'workspace/stimulus.json').write_bytes(data)
    (folder/'task.json').write_text(json.dumps(meta,indent=2)+'\n')
    (folder/'spec.md').write_text(text)
    return folder


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    meta,text,data = derive(plan['extension'])
    folder = ROOT/'tasks'/meta['task_id']
    for f in (Path(__file__),Path(run_v3.__file__),folder/'workspace/stimulus.json',folder/'spec.md',folder/'task.json'):
        require(plan['source_files'][str(f.relative_to(ROOT))]==sha(f),'Unbound source')
    require((folder/'spec.md').read_text()==text and read(folder/'task.json')==meta
            and (folder/'workspace/stimulus.json').read_bytes()==data and run_v3.unchanged(plan),'Changed inputs')
    spec = spec_from_file_location('environment.native_tools.test_extension',run_v3.__file__)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)

    def bound(key):
        require(key==meta['task_id'], 'Wrong extension')
        return run_v3.graders(meta['base_task_id'])

    runner.graders=bound
    return runner.run(planfile,trial_id,out,sudo_password)
