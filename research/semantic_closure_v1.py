"""Reconcile this finite study, including actual VCS receipts and exact file identities.

Selection runs on training projections. This separate accounting step reads
reserved costs and counts only after the selection table has been generated.
"""
from collections import Counter
import json
from pathlib import Path

from research.probe_review_v1 import review
from research.semantic_calibration_v1 import ROOT, BASE, read, require, sha, trials
from research.semantic_distribution_v1 import select

WAVES = ('access', 'probe-results', 'delivery')


def reconcile(events, receipts):
    bank = {(r['trial'], r['job']): r for r in receipts}
    require(len(bank) == len(receipts), 'Repeated probe receipt')
    for event in events:
        job = 'terminal' if event['role']=='terminal' else 'public-%02d' % event['action']
        row = bank.pop((event['trial'], job), None)
        require(row and row['role'] == event['role']
                and row['compile_exit'] == row['simulation_exit'] == 0
                and row['verification_complete'] is True and row['checked'] == 24 * event['probes']
                and row['distinct_signatures'] == event['signatures']
                and row['reward'] == int(event['category']=='pass')
                and all(row[k] == event[k] for k in ('category','detected','source_sha256')),
                'Probe execution differs from artifact')
    require(not bank, 'Unexpected probe job')


def costs(jobs):
    return dict(compilations=sum(j['compile_attempts'] for j in jobs),
                simulations=sum(j['simulation_attempts'] if 'simulation_attempts' in j else j['simulations']
                                for j in jobs),
                **{k:round(sum(j[k] for j in jobs),3) for k in ('compile_seconds','simulation_seconds')})


def close():
    report = ROOT/'results'
    window = read(ROOT/'window.json')
    rows = list(trials(WAVES))
    planned = [e['trial_id'] for b in ('A1','A2','B','F') for e in read(ROOT/(b+'-plan.json'))['episodes']]
    require(planned == [x['trial'] for x in rows] and len(rows) == window['max_starts'], 'Trial count/order')
    selection = select(WAVES)
    require(selection == read(report/'selection.json'), 'Unexpected selection')
    events = review('probe-results')
    require(events == read(ROOT/'probe-review.json'), 'Offline explanation differs')
    reconcile(events['events'], read(ROOT/'probes-audit.json')['evidence'])
    results = selection['all_starts']
    require(results['tokens'] <= window['reported_tokens_stop'], 'Token stop exceeded')
    table = {}
    reserved = []
    for wave in WAVES:
        folder = ROOT/wave
        subset = read(folder/'summary.json')['rows']
        group = read(folder/'independent.json')['rows']
        require([x['trial_id'] for x in subset] == [x['trial_id'] for x in group], 'Reserved identity')
        for row, extra in zip(subset, group):
            exchange = folder/'exchange'/row['trial_id']
            expected = read(exchange/'manifest.json')['files']
            actual = {p.relative_to(exchange).as_posix():sha(p) for p in exchange.rglob('*')
                      if p.is_file() and p != exchange/'manifest.json'}
            require(expected == actual, 'Exchange files incomplete or substituted')
            record = read(exchange/'evaluation/heldout.jsonl')
            grade = record['reserved_evaluation']
            require(row['episode_id'] == record['episode_id'] and grade['source_sha256'] == row['final_sha256']
                    and all(grade[k] == extra[k] for k in ('category','reward')), 'Reserved grade drift')
            require([j['role'] for j in row['observed_grade_costs']] ==
                    ['public']*len(row['tests'])+['terminal'], 'Missing evaluation costs')
        table[wave] = costs([job for r in subset for job in r['observed_grade_costs']])
        reserved.extend(group)
    totals = read(report/'totals.json')
    previous = read(BASE/'results/cumulative.json')
    require(previous['project_records']+len(rows)==totals['project_records'] and
            previous['project_audited']+results['audited']==totals['project_audited'], 'Project totals drift')
    combined = {k: previous['two_calibrations'][k]+results[k] for k in
                ('actual','audited','trusted','one','zero','null','tokens','no_submit')}
    return dict(status='closed_at_planned_start_limit', window_sha256=sha(ROOT/'window.json'),
                plans={b:sha(ROOT/(b+'-plan.json')) for b in ('A1','A2','B','F')},
                scope='Production counts only. Conditions differ. Grade costs exclude admission and offline checks.',
                cumulative_three_studies=combined, starts=len(rows), tokens=results['tokens'],
                actions=results['calls'], executed=sum(x['executed'] for x in rows),
                confirmed_receipts=sum(x['received'] for x in rows), public_and_terminal=table,
                independent=dict(cost=costs([x['cost'] for x in reserved]),
                                 categories=dict(Counter(x['category'] for x in reserved))),
                inventory_sha256=sha(ROOT/WAVES[-1]/'inventory.json'),
                projections={w:sha(ROOT/w/'summary.json') for w in WAVES},
                outputs={k:sha(report/k) for k in ('tasks.csv','trials.csv','totals.json','selection.json')})


if __name__ == '__main__':
    import sys
    result = close()
    with Path(sys.argv[1]).open('x') as file:
        json.dump(result,file,indent=2)
        file.write('\n')
