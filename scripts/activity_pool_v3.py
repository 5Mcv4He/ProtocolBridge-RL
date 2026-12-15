"""Resolve qualified activities by domain, obligation and starting condition."""
import argparse
import json

from environment import activity_feedback_v1
from scripts import activity_pool_v2 as prior
from scripts.activity_replay_v3 import review
from scripts.native_exchange_nested_v1 import export
from task_families.serial_assertions_v1 import task as serial
from task_families.serial_assertions_v2 import task as grouped
from task_families.spmi_scoreboard_v1 import task as scoreboard
from task_families.legacy_repair_v1 import task as legacy
from task_families.bridge_sites_v1 import task as sites
from task_families.fifo_extension_v1 import task as extension
from task_families.probe_reduction_v1 import task as trim
from task_families.fifo_extension_v1.minimum import FAULTS
from task_families.diagnostics_v3 import pool, reduction, feedback
from task_families.diagnostics_v3.overlap import challenge
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha


def _cohort(name):
    path = HOME/(name+'-plan.json')
    design, proof = read(path), read(HOME/(name+'.json'))
    require(design['source'] == sha(ROOT/'task_families/diagnostics_v3/overlap.py')
            and sha(path) == proof['plan_sha256'], 'Changed objective challenge')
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


def separation():
    result = _cohort('separation')
    if (HOME/'depth.json').exists():
        extra = _cohort('depth')
        design = read(HOME/'targeted-plan.json')
        prior_inventory = HOME/'coverage-before.json'
        before = read(prior_inventory)
        index, = before['missing']
        item, = before['groups'][index]['items']
        require(sha(prior_inventory)==design['before'] and design['selected']==item
                and sha(HOME/'window.json')==design['window'] and set(extra)=={item['base']}
                and sha(HOME/'gates'/(item['base']+'-plan.json'))==design['gate']
                and not set(result).intersection(extra),'Invalid supplemental gate')
        result.update(extra)
    require(set(result)=={f.name[:-10] for f in (HOME/'gates').glob('*-plan.json')},
            'Incomplete overlap check')
    return result


def _scoreboard(proof):
    from hashlib import sha256
    from task_families.spmi_scoreboard_v1.gate import controls
    meta, files, _, _ = scoreboard.material()
    sources = {k:sha256(b).hexdigest() for k,_,b,_ in controls()}
    initial = sha256(files['workspace/'+meta['deliverable']].encode()).hexdigest()
    require(proof['accepted'] and proof['submitted'] and proof['task']==meta['task_id']
            and proof['gate']==meta['gate_sha256']
            and proof['source']==sha(ROOT/'task_families/spmi_scoreboard_v1/acceptance.py')
            and proof['registered_calls']==proof['sdk_results']==10
            and proof['model_inference_requests']==proof['observations_exposed_to_model']==0,
            'Incorrect readback mechanism receipt')
    jobs = proof['jobs']
    final = proof['terminal']
    require([(j['source_sha256'],j['reward']) for j in jobs]==[
                (initial,None),(sources['unknown'],0),(sources['reversed'],1)]
            and jobs[0]['category']=='invalid_submission' and jobs[1]['false_alarms']>0
            and all(j['evaluation_role']=='public' for j in jobs)
            and final['evaluation_role']=='terminal' and final['source_sha256']==sources['reversed']
            and final['reward']==1 and final['capture']!=jobs[-1]['capture']
            and all(j['verification_complete'] and j['compile_exit']==j['simulation_exit']==0
                    for j in jobs[1:]+[final]),'Unverified readback submission')
    return dict(domain='spmi', task_id=meta['task_id'], base=meta['base_task_id'], goal=meta['goal'],
                start=meta['condition'], status='qualified', gate=meta['gate_sha256'], file=meta['deliverable'],
                objective_group=meta['goal'], required_faults=['target_alias','offset','unknown_read','write_alarm'],
                runtime=scoreboard.RUNNER, verification='readback_replay')


def sequence_qualified(key,meta):
    from scripts.sequence_acceptance_v1 import validate
    path = HOME/f'sequence-{key}-sdk.json'
    if not path.is_file():
        return False
    plan = read(HOME/'sequence-sdk-plan.json')
    proof = read(path)
    require(key in plan['order'] and plan['window']==sha(HOME/'window.json')
            and proof['source']==plan['adapter'],'Unbound qualification')
    validate(key,meta,proof)
    return True


def entries(compact):
    from task_families.bridge_sites_v1.acceptance import validate
    for key in sites.SITES:
        probe = HOME/f'site-{key}-sdk.json'
        if not probe.is_file():
            continue
        meta, _, _, _ = sites.material(key)
        validate(key,meta,read(probe))
        yield dict(domain='x2p', task_id=meta['task_id'], base=meta['base_task_id'], goal=meta['goal'],
                   start=meta['condition'], status='qualified', gate=meta['gate_sha256'], file=meta['deliverable'],
                   objective_group=meta['goal'], required_faults=[meta['goal']], runtime=sites.RUNNER,
                   verification='site_pins_and_frozen_terminal')
    sdk = HOME/'scoreboard-sdk.json'
    if sdk.is_file():
        yield _scoreboard(read(sdk))
    if legacy.PROOF.is_file() and legacy.HANDOFF.is_file():
        meta, _, _, _ = legacy.material()
        yield dict(domain='x2p', task_id=meta['task_id'], base=meta['base_task_id'], goal=meta['goal'],
                   start=meta['condition'], status='qualified', gate=meta['gate_sha256'], file=meta['deliverable'],
                   objective_group=meta['goal'], required_faults=[meta['goal']], runtime=legacy.RUNNER,
                   verification='handoff_and_frozen_campaign')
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
    if trim.PROOF.is_file():
        for eid in trim.select():
            meta, _, _, z = trim.material(eid)
            if not sequence_qualified(eid,meta):
                continue
            c = z['contract']
            yield dict(domain='apb' if 'registers' in c else 'ahb',task_id=meta['task_id'],
                       base=meta['base_task_id'],goal=meta['goal'],start=meta['condition'],status='qualified',
                       gate=meta['gate_sha256'],file=meta['deliverable'],origin=eid,
                       objective_group='shortest_diagnostic_subsequence',required_faults=list(trim.controls(c)),
                       runtime=trim.RUNNER,verification='pin_trace')
    if extension.PROOF.is_file():
        for label in ('collision','distinct'):
            meta, _, _, _ = extension.material(label)
            if not sequence_qualified(label,meta):
                continue
            yield dict(domain='fifo',task_id=meta['task_id'],base=meta['base_task_id'],goal=meta['goal'],
                       start=meta['condition'],status='qualified',gate=meta['gate_sha256'],file=meta['deliverable'],
                       objective_group='shortest_extension',required_faults=list(FAULTS),
                       runtime=extension.RUNNER,verification='pin_trace')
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
    engines = {x.RUNNER: x for x in (prior.pool, prior.uart, activity_feedback_v1, pool, reduction, serial, feedback, grouped, legacy, scoreboard, sites, extension, trim)}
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
    if engine is sites:
        from scripts.bridge_site_exchange_v1 import export as site_export
        return site_export(path, episode.parent, out)
    return export(path, episode.parent, out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('domain', 'base', 'goal', 'fault', 'verification', 'start'):
        parser.add_argument('--'+field)
    parser.add_argument('--compact', action='store_true', help='Collapse proven objective aliases per start')
    for item in catalog(**vars(parser.parse_args())):
        print(json.dumps(item))
