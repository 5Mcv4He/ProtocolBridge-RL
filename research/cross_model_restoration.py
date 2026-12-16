"""Recover the historical non-X2P derived inputs by plan hash, without inheriting a verdict."""
import argparse
import os
from collections import Counter
from pathlib import Path

from research.cross_model_checkpoint import HOME, dump
from research.cross_model_v1.campaign import lines
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.transport import digest, require

REGISTRY = HOME/'registry'
OUTPUT = HOME/'historical-views.json'


def targets():
    primary = {e['task_id'] for e in lines(REGISTRY/'entries.jsonl')}
    rows = [r for r in lines(REGISTRY/'history.jsonl') if r['task'] not in primary
            and not r['task'].startswith(('axil_to_apb4_', 'x2p_'))]
    plans = {r['plan']:r for r in rows}
    require(None not in plans and len(plans)==len(rows)==49, 'Unexpected historical partition')
    return plans


def resolve(plan, task):
    """Call only the original closed validators. Do not import a module named by manifest data."""
    trial, = plan['trials']
    if 'repair' in trial:
        from environment.native_tools import run_history_repair_v1 as legacy
        require(legacy.unchanged(plan) and sha(trial['admission'])==trial['admission_sha256'],
                'Historical AHB evidence drift')
        root, meta = legacy.repair_view(trial['repair'],plan['domain'],trial['admission'],
                                        Path(plan['config']),trial['task_id'])
        require(meta['repair_id']==task,'Wrong AHB repair')
        return root, trial['task_id'], 'bridge.sv'
    require(trial['task_id']==task,'Wrong trial')
    root = Path('tasks')/task
    meta = read(root/'task.json')
    require(meta['task_id']==task,'Different view')
    if task.startswith('serial_'):
        from task_families.serial_assertions_v2 import task as serial
        serial.bind(plan)
    elif 'probe_goal' in plan:
        from task_families.register_probes_v1 import generate
        generate.bind(plan)
    elif 'transplant' in plan:
        from task_families import ahb_transplant_v1
        ahb_transplant_v1.validate(plan)
    elif 'extension' in plan:
        from task_families import stimulus_extension_v2
        rebuilt, spec, initial = stimulus_extension_v2.derive(plan['extension'])
        require(meta==rebuilt and spec==(root/'spec.md').read_text()
                and initial==(root/'workspace/stimulus.json').read_bytes(), 'Invalid stimulus extension')
    elif 'repair_view' in plan:
        from environment.native_tools import repair_views_v2, repair_semantic_v3
        from task_families import register_faults_v1, register_repair_v2
        choices = {module.__name__:module for module in
                   (repair_views_v2, repair_semantic_v3, register_faults_v1, register_repair_v2)}
        require(plan['runtime'] in choices,'Unknown repair validation')
        choices[plan['runtime']].validate(plan)
    else:
        raise ValueError('Unknown task view')
    return root, meta['base_task_id'], meta['deliverable']


def validate(path, row):
    require(sha(path)==row['plan'],'Wrong frozen plan')
    plan = read(path)
    require(plan['source_files'] and all(sha(f)==h for f,h in plan['source_files'].items()),
            'Historical source mismatch')
    # For native v4 the worker hash is separate from any experiment-specific
    # backend configuration. The original adapter validates the latter.
    worker = plan['config'] if 'repair' in plan['trials'][0] else os.environ.get('PB_CONFIG',Path('.local')/'config.json')
    require(sha(worker)==plan['config_sha256'],'Different worker configuration')
    root, base, file = resolve(plan,row['task'])
    require(sha(root/'spec.md')==row['spec'] and sha(root/'workspace'/file)==row['initial'],
            'Wrong specification or starter')
    return plan, root, base, file


def project(row, plan, base, file):
    require(row['actions']==plan['max_actions'] and row['tests']==plan['max_tests']
            and row['requests']==plan['max_requests'],'Different historical budgets')
    condition = dict(task=row['task'],base=base,file=file,spec=row['spec'],initial=row['initial'],
                     runtime=plan.get('runtime',plan['schema']),feedback=plan.get('feedback'),
                     actions=row['actions'],tests=row['tests'],requests=row['requests'],
                     output=plan['max_output_tokens'],prompt=row['prompt'],protocol=row['protocol'])
    return dict(condition=condition,group=digest(condition),plan=row['plan'],
                dependencies=digest(plan['source_files']),source_count=len(plan['source_files']),
                config=plan['config_sha256'],versions=row['versions_sha256'])


def build(paths):
    index = targets()
    require(paths.keys()==index.keys(),'Missing or extra plan')
    entries = []
    for h,r in index.items():
        plan, _, base, file = validate(Path(paths[h]),r)
        entries.append(project(r,plan,base,file))
    return summarize(entries)


def summarize(entries):
    require([r['plan'] for r in entries]==list(targets()),'Unexpected evidence order')
    for r, original in zip(entries,targets().values()):
        c = r['condition']
        require(all(c[k]==original[k] for k in ('task','spec','initial','actions','tests','requests','prompt','protocol'))
                and r['group']==digest(c) and r['versions']==original['versions_sha256']
                and r['source_count']>0, 'Inconsistent historical mapping')
        root = Path('tasks')/c['task']
        if not c['task'].startswith('repair_a2p_'):
            meta = read(root/'task.json')
            require(meta['base_task_id']==c['base'] and meta['deliverable']==c['file']
                    and sha(root/'spec.md')==c['spec'] and sha(root/'workspace'/c['file'])==c['initial'],
                    'Changed public file')
    return dict(schema='historical-views-v1',reviewer=sha(__file__),history=sha(REGISTRY/'history.jsonl'),
                registry=sha(REGISTRY/'entries.jsonl'),records=len(entries),
                groups=len({r['group'] for r in entries}),
                tasks=len({r['condition']['task'] for r in entries}),
                bases=len({r['condition']['base'] for r in entries}),
                runtime=Counter(r['condition']['runtime'] for r in entries),
                qualification='Original input and source validation only. No reward or current eligibility inherited.',
                rows=entries)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--plan-index',type=Path,help='Trusted local JSON object mapping historical plan digests to original files')
    args = cli.parse_args()
    if args.plan_index:
        result = build(read(args.plan_index))
        dump(OUTPUT,result)
    report = read(OUTPUT)
    require(report==summarize(report['rows']),'Changed historical view inventory')
    print(report['records'],report['tasks'],report['bases'],report['groups'])
