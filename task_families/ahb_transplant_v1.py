"""Transfer a witnessed address relation onto a qualified registered skeleton."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from environment.native_tools import repair_semantic_v3 as profile, run_v4
from task_families.repair_conditions_v2 import ROOT, BRIDGE, observed_address, require, read, sha

STUDY = ROOT/profile.STUDY
TASK = 'rc2_addback_v1'
CONTROL = 'reference_registered'


def assemble(parent):
    require(parent['repair_view']['args']['values'] is True, 'Need the numeric arm')
    grade, anchor = profile.validate(parent)
    backend = grade.__self__
    src = backend.package/'controls'/(CONTROL+'.sv')
    rejected = ROOT/read(STUDY/'header-review.json')['source']
    require(sha(rejected)==read(STUDY/'header-review.json')['source_sha256'], 'Header drift')
    header = rejected.read_bytes().split(b');',1)[0]
    valid = header+b');'+src.read_bytes().split(b');',1)[1]
    import hashlib
    control, = [x for x in read(STUDY/'header-controls.json')['rows'] if x['control']==CONTROL]
    require(control['reward']==1 and hashlib.sha256(valid).hexdigest()==control['source_sha256'],
            'Registered positive control differs')
    line = b"addr_q<=((haddr-BASE)&32'hfffffffc) ^ ((FAULT==1)?32'd4:32'd0);"
    require(valid.count(line)==1 and b'localparam int FAULT=0;' in valid, 'Unexpected scaffold')
    bad = valid.replace(line, b"addr_q<=BASE + ((haddr-BASE)&32'hfffffffc);")
    return bad, control, grade, anchor


def derive(parent, witness):
    bad, control, grade, anchor = assemble(parent)
    folder = Path(witness)
    r = read(folder/'result.json')
    require((folder/'candidate.sv').read_bytes()==bad and r['source_sha256']==sha(folder/'candidate.sv')
            and r['category']=='transaction_functional_error' and r['reward']==0
            and r['audit']['actual_simulations']==1 and r['evaluation_role']=='public'
            and r['input_sha256']==grade.__self__.input_sha256['public']
            and r['evidence_sha256']==sha(folder/'evidence.tgz'), 'No source-bound public witness')
    log = folder/'evidence/grade/sim-reset-0-pipeline-0.log'
    pair = observed_address(log.read_text())
    require(pair==' Observed APB address 0x0000100c, expected 0x00000000.', 'Wrong fault')
    old = ROOT/'tasks'/parent['trials'][0]['task_id']
    spec = (old/'spec.md').read_text()
    require(spec.endswith(pair+'\n'), 'Feedback changed')
    meta = dict(task_id=TASK, base_task_id=BRIDGE, deliverable='bridge.sv',
                condition='error-transplant-v1', origin='synthetic_addback', target='address',
                initial_sha256=r['source_sha256'], positive_sha256=control['source_sha256'],
                witness=r['category'], witness_sha256=sha(folder/'result.json'), log_sha256=sha(log),
                base_qualification_sha256=read(STUDY/'header-plan.json')['admission_sha256'],
                feedback='public_address_pair')
    return meta, spec, bad, grade, anchor


def validate(plan):
    view = plan['transplant']
    require(sha(view['parent'])==view['parent_sha256'], 'Changed parent')
    parent = read(view['parent'])
    require(all(plan['source_files'][k]==v for k,v in parent['source_files'].items()), 'Parent drift')
    for key in ('model','harness','reasoning_effort','prompts','max_tests','max_actions','max_requests',
                'max_trial_seconds','max_output_tokens','config','config_sha256'):
        require(parent[key]==plan[key], 'Condition drift')
    meta, spec, src, grade, anchor = derive(parent,view['witness'])
    trial, = plan['trials']
    require(trial['task_id']==TASK and trial['input_sha256']==grade.__self__.input_sha256,'Wrong trial')
    task = ROOT/'tasks'/TASK
    files = [task/'task.json',task/'spec.md',task/'workspace/bridge.sv']
    for p in files+[Path(__file__),STUDY/'transplant-plan.json']:
        require(plan['source_files'][str(p.relative_to(ROOT))]==sha(p),'Unbound source')
    require(meta==read(files[0]) and spec==files[1].read_text() and src==files[2].read_bytes()
            and run_v4.unchanged(plan), 'Material drift')
    return grade, anchor


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    graders = validate(plan)
    spec = spec_from_file_location('environment.native_tools.transplant_runner',run_v4.__file__)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)

    def bound(key):
        require(key==TASK, 'Unexpected task')
        return graders

    runner.graders = bound
    return runner.run(planfile, trial_id, out, sudo_password)
