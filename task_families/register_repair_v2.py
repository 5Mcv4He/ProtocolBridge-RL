"""Convert one audited public register failure into a full-contract repair."""
import json
from pathlib import Path

from environment.native_tools import run_material_v4, run_v4
from environment.native_tools.package_batch import evidence_files
from importlib.util import module_from_spec, spec_from_file_location
from scripts.check_material_replay_v4 import check
from task_families.repair_conditions_v2 import ROOT, read, require, sha


def derive(episode, index):
    directory = Path(episode)
    plan = read(directory/'freeze.json')
    row, = plan['trials']
    require(plan['domain']=='apb_register_v3' and run_material_v4.unchanged(plan), 'Wrong profile')
    seal = read(directory/'completion.json')
    require(seal['evidence_files']==evidence_files(directory) and check(directory)['accepted'], 'Replay changed')
    require(sha(plan['config'])==plan['config_sha256'] and sha(row['admission'])==row['admission_sha256'],
            'Base dependency changed')
    domain = run_material_v4.load(plan['domain'])
    receipt = domain.validate(row['admission'],plan['config'])
    backend = domain.Backend(receipt['package'],receipt['package_manifest_sha256'],
                             plan['config'],row['inputs'],row['seeds'])
    calls = read(directory/'session/native-calls.json')
    hit, = [c for c in calls if c['action_index']==index]
    run = directory/'session'/('public-%02d'%index)
    public = read(run/'result.json')
    candidate = run/'candidate.sv'
    require(hit['request']['name']=='test' and hit['executed'] and hit['model_receipt_confirmed']
            and hit['observation']['status']=='FAIL' and public['reward']==0
            and public['category']=='transaction_functional_error'
            and public['compile_exit']==public['simulation_exit']==0
            and public['task_id']==receipt['task_id']==row['task_id']
            and public['evaluation_role']=='public' and backend.input_sha256==row['input_sha256']
            and public['frozen_input_sha256']==backend.input_sha256['public']
            and hit['observation']['source_sha256']==sha(candidate)==public['source_sha256'],
            'A witnessed, source-bound public functional failure is required')
    code = candidate.read_bytes()
    spec = (backend.taskdir/'spec.md').read_text().rstrip() + (
        '\n\n## Repair delivery\n\nRepair this implementation. The initial public run reported '
        'a register data or state mismatch. All transfer requirements remain in force.\n')
    meta = dict(task_id='rc2_apb_'+sha(candidate)[:12]+'_v1',base_task_id=row['task_id'],
                deliverable='bridge.sv',condition='register-repair-v2',origin='model_edit',
                possible_multiple_faults=True,initial_sha256=sha(candidate),
                witness=public['category'],witness_sha256=sha(run/'result.json'),
                base_qualification_sha256=row['admission_sha256'],public_action=index,
                parent_trial=row['trial_id'],base_spec_sha256=sha(backend.taskdir/'spec.md'))
    return meta, spec, code, backend


def materialize(episode, index):
    meta, spec, code, _ = derive(episode,index)
    dest = ROOT/'tasks'/meta['task_id']
    (dest/'workspace').mkdir(parents=True, exist_ok=False)
    (dest/'workspace/bridge.sv').write_bytes(code)
    (dest/'spec.md').write_text(spec)
    (dest/'task.json').write_text(json.dumps(meta,indent=2)+'\n')
    return dest


def validate(plan):
    view = plan['repair_view']
    require(sha(Path(view['episode'])/'completion.json')==view['seal'], 'Original evidence changed')
    meta, spec, code, backend = derive(view['episode'],view['index'])
    trial, = plan['trials']
    require(meta['task_id']==trial['task_id'] and backend.input_sha256==trial['input_sha256'], 'View drift')
    folder = ROOT/'tasks'/meta['task_id']
    for f in (Path(__file__),Path(run_v4.__file__),folder/'workspace/bridge.sv',folder/'spec.md',folder/'task.json'):
        require(plan['source_files'][str(f.relative_to(ROOT))]==sha(f),'Unbound source')
    require(meta==read(folder/'task.json') and spec==(folder/'spec.md').read_text()
            and code==(folder/'workspace/bridge.sv').read_bytes() and run_v4.unchanged(plan),'Material drift')
    return backend


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    backend = validate(plan)
    spec = spec_from_file_location('environment.native_tools.apb_repair',run_v4.__file__)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)

    def bound(key):
        require(key==plan['trials'][0]['task_id'], 'Wrong repair view')
        return backend.grade, lambda p,d: backend.grade(p,d,'heldout')

    runner.graders = bound
    return runner.run(planfile,trial_id,out,sudo_password)
