"""Add witnessed diagnostic repairs without changing their parent task's qualification."""
import argparse
import json
from pathlib import Path

from scripts import activity_pool_v4 as previous
from task_families.fifo_identity_v1 import acceptance, task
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


def catalog(domain=None, base=None, goal=None, fault=None, verification=None, start=None, compact=False):
    yield from previous.catalog(domain, base, goal, fault, verification, start, compact)
    if task.SDK.exists():
        row = identity()
        if all(val is None or row[k] == val for k, val in
               zip(('domain','base','goal','verification','start'), (domain,base,goal,verification,start))) and (
                fault is None or fault in row['required_faults']):
            yield row


def resolve(plan):
    row = identity()
    trial, = plan['trials']
    require(trial['task_id'] == row['task_id'] and
            plan['source_files'].get(str(task.SDK.relative_to(ROOT))) == row['sdk'],
            'Unqualified identity repair')
    task.bind(plan)
    return trial['trial_id']


def run(path, out, sudo_password=None):
    plan = read(path)
    if plan['runtime'] == task.RUNNER:
        return task.run(path, resolve(plan), out, sudo_password)
    return previous.run(path, out, sudo_password)


def review(root):
    root = Path(root)
    plan = read(root/'freeze.json')
    if plan['runtime'] == task.RUNNER:
        require(resolve(plan) == root.name, 'Wrong trial')
        return previous.profiles.replay(root, plan, task)
    return previous.review(root)


def deliver(root, out):
    root = Path(root)
    path = root/'freeze.json'
    if read(path)['runtime'] == task.RUNNER:
        review(root)
        return previous.nested.export(path, root.parent, out)
    return previous.deliver(root, out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('domain','base','goal','fault','verification','start'):
        parser.add_argument('--'+key)
    parser.add_argument('--compact', action='store_true')
    for entry in catalog(**vars(parser.parse_args())):
        print(json.dumps(entry))
