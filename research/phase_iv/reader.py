"""Verify a Phase IV public bundle and select reproducible, non-training views."""
from pathlib import Path
from collections import Counter
import argparse
import json

if __package__:
    from research.phase_iii import reader as legacy
else:
    import legacy

require,digest = legacy.require,legacy.digest


def incomplete(d,seen):
    """Check observable prefixes without inventing a submission or a final turn."""
    a = d['audit']
    slot = d['slot']
    name = d['task']['deliverable']
    require(d['provider']=='deepseek' and d['model']=='deepseek-flash' and
            d['token_ids'] is d['behavior_probabilities'] is d['exact_weights'] is None and
            name=='target.sv' and set(d['initial'])=={name,'spec.md'} and
            d['task']['task_id']==slot['task'] and digest(d['initial']['spec.md'])==slot['spec'] and
            digest(d['initial'][name])==slot['initial'] and not a['submitted'] and
            a['reward'] is a['source'] is d['terminal']['reward'] is None and
            d['terminal']['category']==a['category']=='agent_incomplete' and
            not {'submission','reserved','heldout','reference'} & d.keys(),'Wrong partial record')
    if d['schema']=='reservation-stop-1':
        require(a['stop']=='reservation' and d['interruption']['stage']=='reservation' and
                d['interruption']['upper']>0 and len(d['interruption']['request'])==64,
                'Missing declined continuation')
        # Use the finished-action checks only. The caller preserves the stop.
        row = legacy.check(dict(d,schema='public-observation-1'),seen)
        return dict(row,interrupted=True)
    if d['schema']=='public-stop-1':
        require(a['stop']=='public_infrastructure' and d['interruption']['stage']=='public_simulation'
                and d['interruption']['reason']=='timeout_reproduced','Unrecognized timeout')
        # The previous wire format only recognized the pre-dispatch ENV_ERROR.
        # Both have the same visible shape. This view never changes the stored stage.
        return legacy.check(dict(d,interruption=dict(d['interruption'],stage='before_dispatch')),seen)
    require(d['schema']=='truncated-call-1' and a['stop']=='truncated_call' and
            not d['times'] and not d['public'] and a['tests']==0 and
            d['calls'][-1]['response']['choices'][0]['finish_reason']=='length' and
            d['calls'][-1]['response']['usage']['completion_tokens']==slot['limits']['output']
            and all(e['action']['tool']=='read' for e in d['trace']),'Unrecognized truncation')
    row = legacy.check(dict(d,schema='public-observation-1'),seen)
    return dict(row,interrupted=True)


def verify(row,d,seen,by_file):
    slot = d['slot']
    a = d['audit']
    require(set(d).isdisjoint({'reserved','reference','heldout'}) and
            d['model']==row['model']=='deepseek-flash' and d['provider']==row['provider']=='deepseek'
            and all(row[k]==slot[k] for k in ('task','trial','condition','spec','feedback',
                                              'origin','limits','arm'))
            and row['start']==slot['initial'] and row['family']==slot['kind']
            and row['file']==d['task']['deliverable'] and row['parent']==slot.get('parent_trial')
            and all(row[k]==a[k] for k in ('submitted','source','requests','reward','category'))
            and row['category']==d['terminal']['category'] and row['seconds']==d['seconds']
            and abs(row['grade_seconds']-sum(x['seconds'] for x in d['times'].values()))<1e-5
            and abs(row['request_seconds']-sum(x['seconds'] for x in d['calls']))<1e-5,'Index drift')
    done = d['schema']=='public-observation-1'
    counts = legacy.check(d,seen) if done else incomplete(d,seen)
    signals = legacy.signals(d)
    if not done:
        signals['disposition'] = 'interrupted'
    require(counts.items()<=row.items() and signals.items()<=row.items()
            and row['reviewed']==done and row['candidate']==(done and not row['exclude'] and a['reward']==1)
            and row['public_regression']==signals['pass_then_fail'],'Incorrect eligibility or signals')
    names = [slot['initial'],slot['spec']]
    for e in d['trace']:
        if e['executed'] and e['action']['tool']=='edit':
            names.append(digest(e['action']['content']))
    if a['submitted']:
        names.append(a['source'])
    for h in names:
        require(by_file.setdefault(h,row['keep_together'])==row['keep_together'],'Origin split')


def load(root,pin):
    blob = (root/'manifest.json').read_bytes()
    require(digest(blob)==pin,'Untrusted manifest')
    index = json.loads(blob)
    raw = (root/'study.jsonl').read_bytes()
    require(index['schema']=='engineering-observations-4' and digest(raw)==index['table'] and
            all(digest((root/f).read_bytes())==index[f] for f in ('reader.py','legacy.py')),
            'Changed reader or records')
    seen,files,items = set(),{},{}
    for line in raw.splitlines():
        item = json.loads(line)
        row,d = item['evaluation'],item['record']
        verify(row,d,seen,files)
        require(row['trial'] not in items,'Duplicate trial')
        items[row['trial']] = (row,d)
    for r,d in items.values():
        if r['parent']:
            p,doc = items[r['parent']]
            source = p['source']
            if r['origin']=='interrupted_revision':
                last = doc['trace'][-1]
                require(r['cohort']=='page-path' and p['cohort']=='page-budget' and
                        doc['schema']=='public-stop-1' and p['reward'] is None and
                        not p['submitted'] and last['observation']['status']=='ENV_ERROR' and
                        d['slot']['bank']==index['path_review'],'Not an interrupted test')
                source = last['observation']['source_sha256']
            elif r['origin']=='historical_false_accept':
                require(r['cohort']=='pixel-line' and p['cohort']=='pixel-budget' and
                        not p['candidate'] and p['reward']==1 and
                        p['exclude']==['line_width_counterexample'] and
                        d['slot']['bank']==index['review'],'Not a reviewed false acceptance')
            else:
                require(p['reward']==0,'Missing negative parent')
            require(r['task']==p['task'] and r['start']==source and
                    p['keep_together']==r['keep_together'] and p['cohort']==d['slot']['parent_study']
                    and p['condition']==d['slot']['parent_condition'],'Detached failure')
    rows = [r for r,_ in items.values()]
    require(legacy.summary(rows)==index['summary'] and len(seen)==index['summary']['requests']
            and Counter(r['cohort'] for r in rows)==index['cohorts'],'Wrong inventory')
    return list(items.values())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--sha256',required=True)
    cli.add_argument('--filter',action='append',default=[])
    cli.add_argument('--view',default='summary',choices=('summary','evaluation','tasks','solutions',
                                                       'failures','trajectories','repairs','costs'))
    args = cli.parse_args()
    records = legacy.select(load(args.root,args.sha256),args.filter)
    rows = [r for r,d in records]
    if args.view in ('summary','costs'):
        metric = legacy.summary if args.view=='summary' else legacy.panels
        print(json.dumps(metric(rows),indent=2))
        return
    offered = set()
    for r,d in records:
        if args.view=='tasks':
            if r['config'] in offered:
                continue
            offered.add(r['config'])
            data = dict(profile=r['cohort'],slot=d['slot'],initial=d['initial'],config=r['config'])
        elif args.view=='evaluation':
            data = r
        elif args.view=='solutions':
            if not r['candidate'] or r['exclude']:
                continue
            data = dict(evaluation=r,artifact=d['submission'])
        else:
            if args.view=='repairs' and not (r['repair'] and r['candidate']):
                continue
            if args.view=='failures' and r['reward']!=0:
                continue
            data = dict(evaluation=r,record=d)
        print(json.dumps(data,ensure_ascii=False))


if __name__=='__main__':
    main()
