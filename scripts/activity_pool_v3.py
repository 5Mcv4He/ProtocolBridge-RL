"""Resolve qualified activities by domain, obligation and starting condition."""
import argparse
import json

from environment import activity_feedback_v1
from scripts import activity_pool_v2 as prior
from scripts.activity_replay_v3 import review
from scripts.native_exchange import export
from task_families.serial_assertions_v1 import task as serial
from task_families.serial_assertions_v2 import task as grouped
from task_families.legacy_repair_v1 import task as legacy
from task_families.diagnostics_v3 import pool, reduction, feedback
from task_families.diagnostics_v3.overlap import challenge
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha


def separation():
    path = HOME/'separation-plan.json'
    design, proof = read(path), read(HOME/'separation.json')
    require(design['source'] == sha(ROOT/'task_families/diagnostics_v3/overlap.py')
            and sha(path) == proof['plan_sha256'], 'Changed objective challenge')
    require(set(design['contracts']) == {f.name[:-10] for f in (HOME/'gates').glob('*-plan.json')},
            'Incomplete overlap check')
    for k, z in design['contracts'].items():
        c = read(HOME/'gates'/(k+'-plan.json'))['contract']
        require(c['task_id'] == k and z == challenge(c), 'Changed separation witness')
        if 'rows' not in z:
            continue
        jobs = [r for r in proof['jobs'] if r['base'] == k]
        require([(j['goal'], j['reward']) for j in jobs] == [('detect', 1), ('isolate', 0)]
                and jobs[0]['input_sha256'] == jobs[1]['input_sha256']
                and jobs[0]['source_sha256'] == jobs[1]['source_sha256']
                and jobs[0]['evidence_sha256'] != jobs[1]['evidence_sha256']
                and all(j['compile_exit'] == j['simulation_exit'] == 0 and j['verification_complete']
                        and j['evaluation_role'] == 'public'
                        and j['detected'] >= j['distinct_signatures'] for j in jobs), 'Missing collision')
    return design['contracts']


def entries(compact):
    if legacy.PROOF.is_file() and legacy.CHALLENGE.is_file() and len(read(legacy.CHALLENGE)["jobs"]) == 2:
        meta, _, _, _ = legacy.material()
        yield dict(domain='x2p', task_id=meta['task_id'], base=meta['base_task_id'], goal=meta['goal'],
                   start=meta['condition'], status='qualified', gate=meta['gate_sha256'], file=meta['deliverable'],
                   objective_group=meta['goal'], required_faults=[meta['goal']], runtime=legacy.RUNNER,
                   verification='frozen_campaign')
    for row in serial.catalog():
        if row['start']=='write' and (HOME/(row['goal']+'-grouped.json')).is_file():
            # Grammar versions are alternate environments for one sampling option.
            meta, _, _, _ = grouped.material(row['goal'])
            row['grouped_profile'] = dict(task_id=meta['task_id'], runtime=grouped.RUNNER, gate=meta['gate_sha256'])
        yield row
    for row in prior.catalog(compact=compact):
        yield dict(row, start='original')
    overlaps = separation()
    for row in pool.query(status='qualified'):
        if row['runtime'] != pool.RUNNER:
            continue
        group = row['goal']
        if overlaps[row['base']]['status'] == 'same_predicate':
            if compact and group == 'isolate':
                continue
            group = 'detect_or_isolate'
        yield dict(row, objective_group=group, verification='pin_trace', file='tests.json', start='original')
    if reduction.PROOF.is_file():
        for condition in reduction.CONDITIONS:
            meta, _, _, _ = reduction.material(condition)
            yield dict(domain='fifo', task_id=meta['task_id'], base=meta['base_task_id'],
                       goal=meta['goal'], start=condition, status='qualified', gate=meta['gate_sha256'],
                       file=meta['deliverable'], objective_group=meta['goal'],
                       required_faults=['reject_full_exchange'], runtime=reduction.RUNNER, verification='pin_trace')


def catalog(domain=None, base=None, goal=None, fault=None, verification=None, start=None, compact=False):
    for row in entries(compact):
        if (domain in (None, row['domain']) and base in (None, row['base'])
                and goal in (None, row['goal']) and verification in (None, row['verification'])
                and start in (None, row['start']) and (not fault or fault in row['required_faults'])):
            yield row


def resolve_plan(path):
    return _resolve(read(path), catalog())


def _resolve(z, rows):
    trial, = z['trials']
    candidates = [r for r in rows if r['base'] == z['base_task_id'] and r['goal'] == z['goal']]
    for r in list(candidates):
        if 'grouped_profile' in r:
            candidates.append(dict(r, **r['grouped_profile']))
    row, = [r for r in candidates if r['task_id'] == trial['task_id']]
    if row["runtime"] == reduction.RUNNER and row["start"] == "restart" and z["runtime"] == feedback.RUNNER:
        row = dict(row, runtime=feedback.RUNNER)
    require(z['runtime'] == row['runtime'], 'Wrong runner')
    engines = {x.RUNNER: x for x in (prior.pool, prior.uart, activity_feedback_v1, pool, reduction, serial, feedback, grouped, legacy)}
    engine = engines[row['runtime']]
    engine.bind(z)
    return engine, trial['trial_id']


def run(path, out, sudo_password=None):
    engine, eid = resolve_plan(path)
    return engine.run(path, eid, out, sudo_password)


def deliver(episode, out):
    path = episode/'freeze.json'
    engine, eid = resolve_plan(path)
    require(eid == episode.name, 'Unexpected episode directory')
    (prior.review if engine in (activity_feedback_v1, prior.uart) else review)(episode)
    return export(path, episode.parent, out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('domain', 'base', 'goal', 'fault', 'verification', 'start'):
        parser.add_argument('--'+field)
    parser.add_argument('--compact', action='store_true', help='Collapse proven objective aliases per start')
    for item in catalog(**vars(parser.parse_args())):
        print(json.dumps(item))
