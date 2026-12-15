"""Reconstruct missing fault distinctions from tested files, never from held-out outcomes."""
from research.trajectory_uses import load_training
from task_families.diagnostics_v1.objects import LEGAL, controls, parse, predict
from task_families.diagnostics_v1.oracle import score
from task_families.diagnostics_v3.pool import HOME, OLD, read, require, sha


def explain(contract, goal, raw, grade):
    rows = parse(contract, raw)
    keys = LEGAL+controls(contract)
    traces = [predict(contract, rows, k) for k in keys]
    result = score(contract, goal, rows, traces)
    require(result.items() <= grade.items() and grade['evaluation_role'] == 'public'
            and grade['compile_exit'] == grade['simulation_exit'] == 0, 'Not a confirmed public observation')
    if goal == 'shortest_exchange':
        return dict(legal=not any(traces[0]), exposed=traces[0] != traces[keys.index('reject_full_exchange')],
                    length=len(rows), minimal_length=len(rows) == contract['depth']+1)
    groups = {}
    for k, trace in zip(keys[2:], traces[2:]):
        groups.setdefault(trace, []).append(k)
    return dict(missed=groups.pop(traces[0], []), collisions=[v for v in groups.values() if len(v)>1])


def chain(row, folder, contracts):
    """Require a delivered failed test, real change and delivered pass after the final edit."""
    record, = load_training(folder/'manifest.json', row['manifest_sha256'])
    events = [e for e in record['tool_events'] if e['executed']]
    edits = [e['action_index'] for e in events if e['action'].get('tool') == 'edit']
    tests = [e for e in events if e['action'].get('tool') == 'test']
    require(len(tests) == len(row['tests']), 'Test count differs')
    failures, passes, observations = [], [], []
    for test, e, grade in zip(row['tests'], tests, row['grade_audit']):
        digest = test['sha256']
        index = e['action_index']
        require(index == test['action'] and digest == e['observation']['source_sha256'] == grade['source_sha256']
                and grade['evaluation_role'] == 'public', 'Test binding differs')
        step = dict(action=index, source=digest, received=test['received'], category=grade['category'])
        if grade['verification_complete'] and row['base_task_id'] in contracts:
            artifact = folder/'artifacts'/(digest+'.txt')
            require(sha(artifact) == digest, 'Changed tested artifact')
            step['offline'] = explain(contracts[row['base_task_id']], row['goal'], artifact.read_bytes(), grade)
        if test['received'] and test['status'] == 'FAIL' and grade['verification_complete']:
            failures.append(step)
        if test['received'] and test['status'] == 'PASS' and digest == row['final_sha256']:
            passes.append(index)
        observations.append(step)
    strict = bool(row['grade_bound'] and row['outcome']['reward'] == 1 and edits and passes
                  and max(passes) > max(edits) and any(f['action'] < max(edits)
                  and f['source'] != row['final_sha256'] for f in failures))
    return dict(trial=row['trial_id'], strict_chain=strict, public_tests=observations,
                repeated_tests=len(observations)-len({t['source'] for t in observations}))


def analyze():
    contracts = {c['task_id']: c for c in read(OLD/'objects.json')}
    results = []
    for f in sorted(HOME.glob('*/results.json')):
        for r in read(f)['rows']:
            if r.get('visibility'):
                results.append(dict(trial=r['trial_id'], unavailable=r['visibility']))
                continue
            results.append(chain(r, f.parent/'exchange'/r['trial_id'], contracts))
    return results
