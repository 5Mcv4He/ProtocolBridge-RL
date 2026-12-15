"""AHB feedback study with a separately qualified, non-rewriting header gate."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from environment.ahb_semantic_v2 import SemanticBackend, PROFILE
from environment.native_tools import repair_views_v2, run_v4
from task_families.repair_conditions_v2 import ROOT, BRIDGE, read, require, sha

STUDY = 'experiments/rollout-calibration-v2/'
RECEIPTS = [STUDY+n+'.json' for n in ('header-plan','header-controls','header-review')]


def validate(plan):
    view = plan['repair_view']
    require(view['base']==BRIDGE and view['fault']=='history','Unqualified repair view')
    original, _ = repair_views_v2.validate(plan)
    backend = SemanticBackend(original.__self__)
    for name in PROFILE + RECEIPTS + [str(Path(__file__).relative_to(ROOT))]:
        require(plan['source_files'][name]==sha(ROOT/name), 'Changed semantic profile')
    gate, evidence, review = [read(ROOT/name) for name in RECEIPTS]
    require(gate['base']==BRIDGE and gate['sources']==backend.sources and
            gate['admission_sha256']==read(view['args']['freeze'])['trials'][0]['admission_sha256'] and
            gate['public_input_sha256']==backend.input_sha256['public'] and
            evidence['plan_sha256']==sha(ROOT/RECEIPTS[0]) and
            gate['review_sha256']==sha(ROOT/RECEIPTS[2]), 'Gate binding differs')
    expected = {'reference_direct':1,'reference_registered':1,'address_identity':0,'lost_strobe':0}
    require({x['control']:x['expect'] for x in gate['positive_and_negative']}==expected and
            len(gate['positive_and_negative'])==len(evidence['rows'])==4, 'Incomplete controls')
    for case, result in zip(gate['positive_and_negative'], evidence['rows']):
        require(case['control']==result['control'] and case['source_sha256']==result['source_sha256']
                and result['reward']==case['expect'] and result['simulations']>0 and
                ((result['category']=='pass' and result['simulations']==5) if case['expect']
                 else result['category']=='transaction_functional_error'), 'Control mismatch')
    require(set(evidence['rejected_before_launch'])=={'direction','range','order','signed','escape'},
            'Incomplete header challenge')
    return backend.grade, lambda path,dest: backend.grade(path,dest,'heldout')


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    graders = validate(plan)
    spec = spec_from_file_location('environment.native_tools.semantic_runner',run_v4.__file__)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)

    def bound(key):
        require(key==plan['trials'][0]['task_id'], 'Wrong condition')
        return graders

    runner.graders = bound
    return runner.run(planfile, trial_id, out, sudo_password)
