"""Reconcile a fixed public release. No model, network or simulator required."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from research.phase_iv5 import report
from . import matrix, renewal, stability
from .coverage import ROOT, capacity, digest, freeze, read, require


def distribution(items, key):
    return Counter(x[key] for x in items)


def primary(old, extra):
    """Keep the original denominator even for quarantined and still unbound conditions."""
    items = list(renewal.legacy(old, list(read(ROOT/'bindings.jsonl'))))
    parents = {r['trial']:r for r in old}
    groups = defaultdict(list)
    for x in extra:
        if x['study_role']=='field_calibration':
            groups[x['condition']].append(x)
    require(set(groups)<={i['condition'] for i in items}, 'Unrecognized field condition')
    for item in items:
        current = groups[item['condition']]
        require(all(not item['paused'] and item['bound'] and r['task']==item['task']
                    and r['reference_trial'] in item['trials']
                    and all(r[k]==parents[r['reference_trial']][k]
                            for k in ('spec','initial','verifier','file')) for r in current), 'Qualification mismatch')
        done = sum(r['reviewed'] for r in current)
        state = ('quarantine' if item['paused'] else 'renewed' if done>=item['fresh_after_gate']
                 else 'in_progress' if current else 'awaiting_controls')
        yield dict(item, renewal=state, current=report.counts(current),
                   fresh_trials=sorted(r['trial'] for r in current))


def instruments(rows):
    """Count a submission only on a source-linked terminal log, never its public tests."""
    live = [r for r in rows if r['study_role']=='field_calibration']
    terminal = []
    evidence = Counter()
    for r in live:
        linked = False
        for job in r['industrial_jobs']:
            if job['stage'] not in ('live terminal','live public'):
                continue
            evidence[job['stage']+' '+job['tool']] += len(job['logs'])
            if job['stage']=='live terminal':
                require(r['submitted'] and r['source']==job['source'], 'Unrelated submission')
                linked = True
        if linked:
            terminal.append(r)
    return dict(starts=len(live), submitted=sum(r['submitted'] for r in live),
                terminal_trials=len(terminal), terminal_files=len({r['source'] for r in terminal}),
                terminal_tasks=len({r['task'] for r in terminal}), log_counts=evidence)


def aggregate(rows):
    old = [r for r in rows if r['phase']!='IV.6']
    new = [r for r in rows if r['phase']=='IV.6']
    groups = defaultdict(list)
    for r in new:
        groups[r['study_role']].append(r)
    require(len(old)==8390 and len(set(r['trial'] for r in rows))==len(rows)
            and all(r['provider']=='deepseek' for r in new),'Changed population')
    repeats = stability.progress(list(read(ROOT/'original.jsonl')),old,groups['calibration'])
    primary_rows = list(primary(old,new))
    target = {r['config'] for r in read(ROOT/'standard.jsonl')}
    observed = distribution([r for r in groups['standard'] if r['reviewed']], 'config')
    require(len(target)==27 and set(observed)==target and min(observed.values())>=5,
            'Incomplete standard panel')
    roles = {k:stability.rates(v) for k,v in groups.items()}
    totals = stability.rates(new)
    for metric in ('records','reviewed','submitted','success','failed','null','repair','tokens','requests'):
        require(sum(x[metric] for x in roles.values())==totals[metric],'Role totals disagree')
    return dict(historical=report.counts(old), current=totals, combined=report.counts(rows),
                roles=roles, standard=stability.repeats(groups['standard']),
                primary_state=distribution(primary_rows,'renewal'),
                legacy_capacity=capacity(old), instruments=instruments(new),
                starts_before=repeats['original']['starts'], starts_after=repeats['exposure']['starts'],
                audited=repeats['audited'], remaining=repeats['remaining'],
                binary=distribution(repeats['cells'],'binary')), repeats['cells'], primary_rows


def publish(joint, out, expected):
    manifest, = read(joint/'manifest.jsonl')
    ledger = joint/'ledger.jsonl'
    require(expected==manifest['ledger']==digest(ledger) and
            digest(joint/'eligibility.jsonl')==manifest['uses'], 'Changed joint export')
    rows = list(read(ledger))
    summary,cells,legacy = aggregate(rows)
    out.mkdir()
    outputs = {name:freeze(out/(name+'.jsonl'),items)
               for name,items in [('configuration',cells),('primary',legacy)]}
    if 'extension_index' in manifest:
        from .continuation import report as continuation
        scope = list(continuation(rows))
        outputs['extension'] = freeze(out/'extension.jsonl',scope)
        summary['extension'] = {k:distribution(scope,k) for k in ('historical','starts','reviewed','binary')}
    if 'earlier_index' in manifest:
        from .earlier_check import compare
        scope = list(compare(rows,read(ROOT/'earlier/plan.jsonl')))
        outputs['earlier'] = freeze(out/'earlier.jsonl',scope)
        summary['earlier'] = {k:distribution(scope,k) for k in ('history','starts','added','binary')}
    coverage = matrix.build(ledger,out/'coverage',list(matrix.new_starts()))
    for name in ('requirements','matrices'):
        outputs[name] = digest(out/'coverage'/(name+'.jsonl'))
    summary.update(coverage=coverage, outputs=outputs, ledger=expected, eligibility=manifest['scope'])
    freeze(out/'report.jsonl',[summary])
    return summary


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('joint',type=Path)
    p.add_argument('destination',type=Path)
    p.add_argument('--sha256',required=True)
    args = p.parse_args()
    result = publish(args.joint,args.destination,args.sha256)
    print(result['combined']['records'],result['primary_state'],result['remaining'])
