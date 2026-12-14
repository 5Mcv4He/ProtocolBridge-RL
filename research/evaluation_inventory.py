"""Rebuild the census from registered tasks, checked local packages and exchange manifests.

The report is a read-only projection, never a substitute for runner admission.
Only training-side records enter the observation table.
"""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from research.trajectory_uses import inventories, load_training, sha

BASE = Path('experiments/task-space-v2')
HISTORY = BASE / 'exchange-inventory-v8.json'
ORIGINAL = BASE / 'ahb-banked-production-v1/pool.json'
INTERRUPTED = Path('experiments/task-space-v1/interrupted-v1')
FINITE = Path('tasks/artifact-registry-v4.json')


def read(path):
    return json.loads(Path(path).read_text())


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def finite(path=FINITE):
    data = read(path)
    if 'base_registry' in data:
        yield from finite(data['base_registry'])
    yield from data.get('tasks', data.get('additional_tasks', []))


def domain(task):
    forms = {
        'fifo_checker': ('FIFO event monitor', 'checker'),
        'register_checker': ('register event predictor', 'checker'),
        'i2c_completion': ('I2C write sink', 'scaffold_completion'),
        'i2c_sink': ('I2C write sink', 'rtl_implementation'),
        'bitfold_cell': ('population count', 'structure_optimization'),
        'bitfold': ('combinational datapath', 'synthesis_repair'),
        'accumulator': ('synchronous arithmetic', 'rtl_repair'),
        'status': ('status register', 'rtl_repair'),
        'swd': ('SWD read target', 'rtl_implementation'),
        'rffe': ('RFFE register target', 'rtl_implementation'),
        'uart': ('UART transmitter', 'rtl_repair'),
        'x2p_stimulus': ('AXI4-Lite to APB4 stimulus', 'stimulus_generation'),
    }
    return next(pair for prefix, pair in forms.items() if task.startswith(prefix+'_'))


def legacy():
    from environment.artifact_task.dispatch_v12 import graders
    roots = {x['task_id']: x for x in read('tasks/registry.json')['tasks']}
    for t in read('experiments/composed-stage-v1/task-inventory.json')['tasks']:
        key, spec = t['task_id'], Path(t['spec'])
        root = roots.get(key)
        initial = spec.parent / 'workspace/bridge.sv'
        if not initial.exists():
            initial = spec.parent / 'initial.sv'
        if root:
            if sha(root['spec']) != sha(spec) or root['version'] != t['version']:
                raise ValueError('Registry drift')
        else:
            summary = read(t['historical_admission'])
            if not summary['accepted'] or summary['task_id'] != key:
                raise ValueError('Historical admission mismatch')
        yield dict(task_id=key, group='historical_x2p', family=t.get('family', key),
                   interface='AXI4-Lite subordinate to APB4 requester', form='rtl_implementation',
                   capabilities=t['capabilities'], parameters=t.get('parameters'),
                   base_task_id=key, spec_sha256=sha(spec), initial_sha256=sha(initial),
                   spec=str(spec), version=t['version'], origin=t['origin'],
                   verifier=root['verifier'] if root else read(spec.parent/'task.json')['verifier'],
                   historical_evidence=t['historical_admission'], status='requires_frozen_runtime_check')
    for t in finite():
        key = t['task_id']
        meta = read(t['metadata'])
        if meta['task_id'] != key:
            raise ValueError('Finite task mismatch')
        # Resolve the actual grader pair and its task-specific checks without launching EDA.
        if not all(callable(fn) for fn in graders(key)):
            raise ValueError('Missing grader')
        interface, form = domain(key)
        yield dict(task_id=key, group='historical_finite', family=meta.get('family',meta.get('schema')),
                   interface=interface, form=form, capabilities=t['capabilities'],
                   base_task_id=key.replace('i2c_completion_', 'i2c_sink_'),
                   parameters={k: meta[k] for k in ('mode','depth','width') if k in meta},
                   initial_sha256=sha(t['initial_artifact']), spec_sha256=sha(t['spec']),
                   origin=meta.get('source_origin') or meta.get('initial_origin') or meta.get('initial_source_origin'),
                   spec=t['spec'], version=meta['version'], verifier=t['effective_verifier'],
                   runner=t['runtime'], historical_evidence=t['quality_evidence'],
                   quality_sha256=sha(t['quality_evidence']), status='grader_resolved_runtime_pending')


def generated(pool):
    original = {x['task_id'] for x in read(ORIGINAL)['tasks']}
    if not original.issubset({x['task_id'] for x in pool['tasks']}):
        raise ValueError('Missing original pool entry, review before changing denominator')
    for t in pool['tasks']:
        key = t['task_id']
        if sha(t['admission']) != t['admission_sha256']:
            raise ValueError('Admission changed')
        a = read(t['admission'])
        p = Path(a['package'])
        if 'domain' in t:
            contract = read(p/'contract.json')
            spec = p/'spec.md'
            interface = ('APB4 completer' if key.startswith('apb_register_')
                         else 'AHB-Lite subordinate to APB4 requester')
        else:
            contract = read(p/'family-manifest.json')['parameters']
            spec = p/'tasks'/key/'spec.md'
            interface = 'AXI4-Lite subordinate to APB4 requester'
        if a['task_id'] != key or contract['task_id'] != key:
            raise ValueError('Package identity mismatch')
        yield dict(task_id=key, base_task_id=key, group='original_pool' if key in original else 'pool_increment',
                   interface=interface, family=t['family'], form=t['task_form'], capabilities=t['capabilities'],
                   parameters={k:v for k,v in contract.items() if k not in ('task_id','purpose')},
                   spec_sha256=sha(spec), initial_sha256=t['initial_sha256'], origin='generated_template',
                   verifier=t.get('domain', t['family']), runner=t['runner'], status=t['status'],
                   admission_sha256=t['admission_sha256'], package_sha256=t['package_manifest_sha256'],
                   consumer_sha256=t.get('consumer_qualification_sha256'))


def tasks(pool):
    rows = [*legacy(), *generated(pool)]
    if len({x['task_id'] for x in rows}) != len(rows):
        raise ValueError('Duplicate task identity')
    return {x['task_id']:x for x in rows}


def observation(r, manifest):
    cohort = dict(r.get('cohort') or {})
    for name in ('model', 'study'):
        if name in r:
            cohort[name] = r[name]
    repeat = cohort.pop('repeat', None)
    inputs = r.get('task_inputs') or {}
    token = r['resources'].get('tokens')
    if isinstance(token, dict):
        token = token.get('totalTokens')
    task, versions, outcome = r['task_id'], r['versions'], r['outcome']
    notice = None
    if task.startswith('uart_tx_'):
        notice = 'prior_uart_verifier'
    if task.startswith('apb_register_') and cohort.get('domain') != 'apb_register_v3':
        notice = 'prior_register_profile'
    costs = r['resources']
    return dict(task_id=r.get('base_task_id', task), condition_task=task,
                episode_id=r['episode_id'], manifest_sha256=manifest, exchange=r['schema'],
                condition=cohort, repeat=repeat, profile_review=notice, versions_sha256=digest(versions),
                plan_sha256=versions.get('plan_sha256'), admission_sha256=versions.get('admission_sha256'),
                prompt_sha256=digest(r['initial_prompt']) if r.get('initial_prompt') else None,
                start_sha256=next((v['sha256'] for k,v in inputs.items()
                                   if 'initial' in k and isinstance(v, dict)), None),
                tool_trajectory=bool(r.get('tool_events')), tokens=token,
                cost={k:costs[k] for k in ('wall_seconds','model_step_wall_seconds','model_request_wall_seconds',
                      'compile_wall_seconds','simulation_wall_seconds','actions','edits','public_test_calls') if k in costs},
                final_sha256=(r.get('final_submission') or {}).get('sha256'),
                raw_reward=outcome['reward'], category=outcome['category'],
                valid_submission=outcome.get('valid_submission', outcome.get('submitted')))


def baseline(manifest):
    rows = []
    for path, h in inventories(Path('.'), HISTORY, manifest):
        rows.extend(observation(r,h) for r in load_training(path,h))
    info = read(INTERRUPTED/'summary.json')
    incomplete = read(INTERRUPTED/'original-export/research/started.jsonl')
    if incomplete['training_exported'] or info['training_exported'] or info['started'] != 1:
        raise ValueError('Review interruption separately')
    rows.append(dict(task_id=incomplete['task_id'], condition_task=incomplete['task_id'],
                     episode_id=incomplete['started_record_sha256'], evidence_sha256=sha(INTERRUPTED/'summary.json'),
                     plan_sha256=info['study_plan_sha256'], exchange=None, tool_trajectory=False,
                     tokens=info['reported_tokens'], cost={k:info[k] for k in ('wall_seconds','edits','actions','public_test_calls')},
                     raw_reward=info['original_reward'], category=info['original_category'],
                     valid_submission=False, profile_review='separately_reviewed_interruption'))
    header = read(HISTORY)
    if (len(rows) != header['records'] or len({r['episode_id'] for r in rows}) != len(rows)
            or sum(r['tool_trajectory'] for r in rows) != header['available_tool_trajectories']):
        raise ValueError('Historical research or tool denominator mismatch')
    return rows


def counts(rows):
    return dict(records=len(rows), tool_trajectories=sum(r['tool_trajectory'] for r in rows),
                valid_submissions=sum(r['valid_submission'] is True for r in rows),
                **{label:sum(r['raw_reward']==v for r in rows)
                   for label,v in [('one',1), ('zero',0), ('null',None)]})


def assemble(items, rows):
    grouped = defaultdict(list)
    for row in rows:
        if row['task_id'] not in items:
            raise ValueError('Orphan observation')
        grouped[row['task_id']].append(row)
    for key,item in items.items():
        group = grouped.get(key, [])
        item['historical'] = counts(group)
        matched = [r for r in group if item.get('admission_sha256')
                   and item['admission_sha256']==r.get('admission_sha256') and key==r['condition_task']]
        item['historical_exact_admission_links'] = len(matched)
    return dict(schema='rollout-census-baseline-v1', history_sha256=sha(HISTORY),
                scope='Historical raw tallies only. Do not pool conditions or infer current eligibility from these counts.',
                groups=dict(Counter(t['group'] for t in items.values())),
                history=counts(rows), historical_identities_with_records=len(grouped),
                tasks=list(items.values()), historical_observations=rows)


if __name__ == '__main__':
    from environment.task_pool_v9 import query
    parser = argparse.ArgumentParser()
    parser.add_argument('index',type=Path)
    parser.add_argument('v2_manifest',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    inventory = assemble(tasks(query(args.index)),baseline(args.v2_manifest))
    with args.out.open('x') as f:
        json.dump(inventory,f,indent=2,ensure_ascii=False)
        f.write('\n')
    print({k:v for k,v in inventory.items() if not isinstance(v,list)})
