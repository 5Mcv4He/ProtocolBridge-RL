"""Isolate update rules on a previously accepted APB register implementation."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import hashlib
import json
from task_families import register_repair_v2 as parent
from task_families.repair_conditions_v2 import ROOT, read, require, sha

run_v4 = parent.run_v4
ORIGINAL = '166c995d0539698bc46fd11efa28b0407abfc42df306c15836d365e9234ac5ac'
FAULTS = {
    'replace': ('rw_as_clear',),
    'clear': ('clear_as_rw',),
    'lanes': ('reverse_rw_strobes',),
    'joint': ('rw_as_clear', 'reverse_rw_strobes'),
}
RULES = {
    'rw_as_clear': (b'(reg_rw & ~rw_enable) |\n                              (pwdata & rw_enable)',
                    b'reg_rw & ~(pwdata & rw_enable)'),
    'clear_as_rw': (b'reg_w1c &\n                               ~(pwdata & w1c_enable)',
                    b'(reg_w1c & ~w1c_enable) | (pwdata & w1c_enable)'),
    'reverse_rw_strobes': (b'rw_enable = {\n     {8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}}',
                           b'rw_enable = {\n     {8{pstrb[0]}}, {8{pstrb[1]}}, {8{pstrb[2]}}, {8{pstrb[3]}}'),
}


def produce(valid, fault):
    require(hashlib.sha256(valid).hexdigest()==ORIGINAL, 'Unexpected parent bytes')
    require(fault in FAULTS, 'Unsupported mechanism')
    raw = valid
    for rule in FAULTS[fault]:
        old, new = RULES[rule]
        require(raw.count(old)==1, 'Ambiguous edit')
        raw = raw.replace(old, new)
    require(raw!=valid, 'No change')
    return raw


def baseline(episode):
    episode = Path(episode)
    meta, _, _, backend = parent.derive(episode,4)
    require(meta['parent_trial']=='rc2-p3-00', 'Unexpected source episode')
    accepted = episode/'session/terminal/candidate.sv'
    require(sha(accepted)==ORIGINAL, 'Unexpected accepted file')
    for role, key in [('public','public-07'),('terminal','terminal')]:
        folder = episode/'session'/key
        result = read(folder/'result.json')
        require(sha(folder/'candidate.sv')==result['source_sha256']==ORIGINAL and
                result['evaluation_role']==role and result['frozen_input_sha256']==backend.input_sha256[role]
                and result['reward']==1 and result['verification_complete']
                and result['checked']==result['expected_transfers']>0, 'Unverified positive')
    return accepted.read_bytes(), backend, meta


def checked(case, expected, backend, positive):
    from environment.native_tools.package_batch import evidence_files
    from environment.register_backend_v3 import audit, check_toolchain, EXECUTION_FILES
    seal = read(case/'completion.json')
    require(seal['evidence_files']==evidence_files(case) and
            seal['result_sha256']==sha(case/'result.json'), 'Changed witness')
    result = {}
    for role, key in [('public','public-01'),('terminal','terminal')]:
        root = case/'session'/key
        record = read(root/'result.json')
        source = hashlib.sha256(expected).hexdigest()
        run = root/'evidence'
        request = read(run/'request.json')
        require(request==read(root/'deployment.json')['request']
                and request['identity']==backend.identity(role,source)
                and request['module']=='verification_components.register_source_v3.campaign'
                and all(request['files'][n]==backend.sources[n] for n in EXECUTION_FILES)
                and sha(run/'candidate.sv')==sha(root/'candidate.sv')==record['source_sha256']==source
                and sha(run/'input.json')==record['frozen_input_sha256']==backend.input_sha256[role]
                and read(run/'contract.json')==backend.contract and read(root/'job.json')['exit_code']==0
                and record['evidence_sha256']==sha(root/'evidence.tgz')
                and record['evaluation_role']==role and record['variant']==0
                and record['package_manifest_sha256']==backend.manifest_sha256
                and record['task_id']==backend.task['task_id']
                and all(record[k]==v for k,v in read(run/'grade/result.json').items()),
                'Control execution drift')
        replay = audit(run/'grade',backend.contract,read(backend.inputs[role]),source,
                       sha(run/'config.json'),backend.cfg['environment_entry_sha256'])
        check_toolchain(replay['toolchain'],backend.cfg['toolchain'])
        require(record['audit']==replay and record['compile_exit']==record['simulation_exit']==0
                and record['reward']==replay['projected']['reward']==int(positive)
                and record['category']==('pass' if positive else 'transaction_functional_error'),
                'Expected a real functional verdict')
        if positive:
            require(record['checked']==record['expected_transfers']>0 and record['verification_complete'],
                    'Incomplete positive')
        else:
            require('[PB_FUNCTION] Register data/state mismatch' in
                    (run/'grade/simulation.log').read_text(), 'Wrong rejection path')
        result[role] = {k:record[k] for k in ('source_sha256','frozen_input_sha256','category',
                        'reward','compile_exit','simulation_exit','compile_wall_seconds',
                        'simulation_wall_seconds','evidence_sha256')}
        result[role].update(result_sha256=sha(root/'result.json'),checked=record.get('checked'))
    return result


def derive(episode, controls, fault):
    valid, backend, base = baseline(episode)
    code = produce(valid, fault)
    positive = checked(Path(controls)/'legal',valid,backend,True)
    negative = checked(Path(controls)/fault,code,backend,False)
    meta = dict(task_id='sc1_'+fault+'_v1',base_task_id=base['base_task_id'],
                deliverable='bridge.sv',condition='register-faults-v1',origin='controlled',
                parent_trial=base['parent_trial'],positive_sha256=ORIGINAL,
                changes=list(FAULTS[fault]),initial_sha256=negative['public']['source_sha256'],
                base_qualification_sha256=base['base_qualification_sha256'],
                base_spec_sha256=base['base_spec_sha256'],witness=negative['public']['category'],
                controls=dict(positive=positive,negative=negative))
    spec = (backend.taskdir/'spec.md').read_text().rstrip() + (
        '\n\n## Repair delivery\n\nRepair this implementation. The initial public run reported '
        'a register data or state mismatch. All transfer requirements remain in force.\n')
    return meta, spec, code, backend


def materialize(episode, controls, fault):
    meta, spec, code, _ = derive(episode,controls,fault)
    folder = ROOT/'tasks'/meta['task_id']
    (folder/'workspace').mkdir(parents=True,exist_ok=False)
    (folder/'workspace/bridge.sv').write_bytes(code)
    (folder/'spec.md').write_text(spec)
    (folder/'task.json').write_text(json.dumps(meta,indent=2)+'\n')
    return folder


def validate(plan):
    view = plan['repair_view']
    require(sha(Path(view['episode'])/'completion.json')==view['seal'], 'Original evidence changed')
    meta, spec, code, backend = derive(view['episode'],view['controls'],view['fault'])
    trial, = plan['trials']
    require(plan['config']==read(Path(view['episode'])/'freeze.json')['config'] and
            plan['config_sha256']==sha(ROOT/'.local/config.json'), 'Config drift')
    require(meta['task_id']==trial['task_id'] and backend.input_sha256==trial['input_sha256'], 'View drift')
    folder = ROOT/'tasks'/meta['task_id']
    for f in (Path(__file__),Path(parent.__file__),Path(run_v4.__file__),folder/'workspace/bridge.sv',folder/'spec.md',folder/'task.json'):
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
