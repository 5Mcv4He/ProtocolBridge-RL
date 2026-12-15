"""Add witnessed diagnostic repairs without changing their parent task's qualification."""
import argparse
import json
from pathlib import Path

from scripts import activity_pool_v4 as previous
from task_families.capsule_repair_v1 import acceptance as bridge
from task_families.fifo_identity_v1 import acceptance, task
from task_families.io_patch_v1 import task as patch, patch as corrections
from task_families.diagnostics_v1.bank import controls
from task_families.diagnostics_v3.pool import ROOT, read, require, sha


def identity():
    source = read(task.GATE)['episode']
    meta, _, _, design = task.material(source)
    proof = read(task.SDK)
    acceptance.validate(source, meta, proof)
    return dict(domain='fifo', task_id=meta['task_id'], base=meta['base_task_id'], goal=meta['goal'],
                start=meta['condition'], status='qualified', gate=meta['gate_sha256'],
                file=meta['deliverable'], objective_group='repair_one_id', alternatives=[],
                required_faults=list(controls(design['contract'])), runtime=task.RUNNER,
                verification='pin_trace_and_one_identity', parent_episode=source, sdk=sha(task.SDK))


def additions():
    if task.SDK.exists():
        yield identity()
    for path in sorted(patch.SDK.glob('*.json')):
        key = path.stem
        meta,_ = patch.eligible(key)
        table, = [t for eid,t,_ in corrections.origins() if eid==key]
        changes = corrections.goal(table)
        faults = {('input_' if name[0] in 'ab' else 'output_')+('hold' if name.endswith('min') else 'setup')
                  for name in changes}
        yield dict(domain='timing', task_id=meta['task_id'], base=meta['base_task_id'], goal=meta['goal'],
                   start=meta['condition'], status='qualified', gate=meta['gate_sha256'],
                   file=meta['deliverable'], objective_group='repair_delay_'+key, alternatives=[],
                   required_faults=sorted(faults),
                   runtime=patch.RUNNER, verification='dc_pt_sparse_correction', parent_episode=key, sdk=sha(path))
    for path in sorted(bridge.task.SDK.glob('*.json')):
        key = path.stem
        sample = bridge.representative(key)
        if not (bridge.POSITIVE/(sample+'.json')).is_file():
            continue
        meta,_ = bridge.eligible(key)
        yield dict(domain='x2p', task_id=meta['task_id'], base=key, goal=meta['goal'],
                   start=meta['condition'], status='qualified', gate=meta['gate_sha256'],
                   file=meta['deliverable'], objective_group=meta['goal'], alternatives=[],
                   required_faults=[meta['goal']], runtime=bridge.task.RUNNER,
                   verification='capsule_pins_and_full_suite', sdk=sha(path), terminal_control=sample)


def catalog(domain=None, base=None, goal=None, fault=None, verification=None, start=None, compact=False):
    yield from previous.catalog(domain, base, goal, fault, verification, start, compact)
    for row in additions():
        if all(val is None or row[k] == val for k, val in
               zip(('domain','base','goal','verification','start'), (domain,base,goal,verification,start))) and (
                fault is None or fault in row['required_faults']):
            yield row


def resolve(plan):
    require(plan.get('runtime') in ENGINES,'Missing or unknown derived runtime')
    trial, = plan['trials']
    if plan['runtime'] == patch.RUNNER:
        meta,deps = patch.eligible(plan['start_condition'].removeprefix('patch_'))
        require(trial['task_id']==meta['task_id'] and deps.items()<=plan['source_files'].items(),
                'Unqualified timing patch')
        patch.bind(plan)
        return trial['trial_id']
    if plan['runtime'] == bridge.task.RUNNER:
        meta,deps = bridge.eligible(plan['base_task_id'])
        require(trial['task_id']==meta['task_id'] and deps.items()<=plan['source_files'].items(),
                'Unqualified capsule')
        bridge.task.bind(plan)
        return trial['trial_id']
    row = identity()
    require(trial['task_id'] == row['task_id'] and
            plan['source_files'].get(str(task.SDK.relative_to(ROOT))) == row['sdk'],
            'Unqualified identity repair')
    task.bind(plan)
    return trial['trial_id']


ENGINES = {task.RUNNER:task, bridge.task.RUNNER:bridge.task, patch.RUNNER:patch}


def run(path, out, sudo_password=None):
    plan = read(path)
    if plan['runtime'] in ENGINES:
        return ENGINES[plan['runtime']].run(path, resolve(plan), out, sudo_password)
    return previous.run(path, out, sudo_password)


def review(root):
    root = Path(root)
    plan = read(root/'freeze.json')
    if plan['runtime'] in ENGINES:
        require(resolve(plan) == root.name, 'Wrong trial')
        return previous.profiles.replay(root, plan, ENGINES[plan['runtime']])
    return previous.review(root)


def deliver(root, out):
    root = Path(root)
    path = root/'freeze.json'
    engine = ENGINES.get(read(path)['runtime'])
    if engine:
        review(root)
        exporter = previous.site_export if engine is bridge.task else previous.nested
        return exporter.export(path, root.parent, out)
    return previous.deliver(root, out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('domain','base','goal','fault','verification','start'):
        parser.add_argument('--'+key)
    parser.add_argument('--compact', action='store_true')
    for entry in catalog(**vars(parser.parse_args())):
        print(json.dumps(entry))
