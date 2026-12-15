"""Use one qualified artifact transport with a closed set of repair views."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from environment.native_tools import run_v4
from task_families.repair_conditions_v2 import ROOT, BRIDGE, derive, bridge_context, read, require, sha


def validate(plan):
    view = plan['repair_view']
    meta, spec, source = derive(view['base'],view['fault'],**view['args'])
    trial, = plan['trials']
    require(meta['task_id']==trial['task_id'], 'View mismatch')
    task = ROOT/'tasks'/meta['task_id']
    files = [task/'spec.md',task/'task.json',task/'workspace'/meta['deliverable']]
    for path in files+[Path(__file__), ROOT/'task_families/repair_conditions_v2.py',Path(run_v4.__file__)]:
        require(plan['source_files'][str(path.relative_to(ROOT))]==sha(path), 'Unbound view')
    require(files[0].read_text()==spec and read(files[1])==meta and files[2].read_bytes()==source,
            'Noncanonical starter or task')
    require(run_v4.unchanged(plan), 'Frozen source mismatch')
    if view['base'] != BRIDGE:
        return run_v4.graders(view['base'])
    _, backend = bridge_context(view['args']['freeze'])
    require(backend.input_sha256 == trial['input_sha256'], 'Grade roles differ')
    return backend.grade, lambda path,dest: backend.grade(path,dest,'heldout')


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    graders = validate(plan)
    spec = spec_from_file_location('environment.native_tools.condition_runner',run_v4.__file__)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)

    def bound(key):
        require(key==plan['trials'][0]['task_id'], 'Wrong condition')
        return graders

    runner.graders = bound
    return runner.run(planfile, trial_id, out, sudo_password)
