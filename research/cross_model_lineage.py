"""Review a fixed primary prefix and its two adaptive branches. Never rank by reserved scores."""
import argparse
from collections import Counter, defaultdict
from research.cross_model_checkpoint import HOME, dump, read, sha, verify
from research.cross_model_followup import rebuild
from research.cross_model_append import extract
from research.cross_model_v1 import exchange
from research.cross_model_v1.transport import require


def parents(derived, primary):
    links = {}
    for condition in read(derived/'phase-scope.json')['conditions']:
        origin = condition['origin']
        row = primary[origin]
        require(row.get('source', row.get('candidate')) == condition['source'], 'Changed bridge origin')
        key = condition['task']['task_id']
        links[key] = dict(trial=origin, kind=condition['origin_kind'], file=condition['source'],
                          mechanism=condition['mechanism'])
    for slot in read(derived/'append-scope.json')['schedule']:
        evidence = extract(slot['parent'])
        require(evidence['source'] == slot['source'] and evidence['trial'] in primary,
                'Different public failure')
        key = 'mixed_apb_extend_' + evidence['source'][:12]
        links[key] = dict(trial=evidence['trial'], kind='observed_failed_input', file=evidence['source'],
                          action=evidence['action'])
    require(len(links) == 5, 'Missing adaptive condition')
    return links


def annotate(row, projection, group, branch, origin):
    data = dict(trial=row['trial'], task=row['task'], provider=row['provider'], keep_together=group,
                branch=branch, origin=origin, category=row['category'], reward=row['reward'])
    if projection is None:
        require(row['reward'] is None and not row.get('submitted'), 'Interrupted trial has a score')
        return dict(data, uses=['interruption_review_only'], tokens=row['usage']['tokens'])
    info = exchange.analyze(projection)
    require(all(info[k] == row[k] for k in ('provider','task','trial','category','reward','source')),
            'Wrong replayed row')
    tags = []
    if info['reward'] is None:
        tags.append('invalid_or_unrated' if info['submitted'] else 'unsubmitted')
    else:
        require(info['submitted'] and info['source'], 'Missing scored file')
        tags.append('correct_delivery_candidate' if info['reward'] == 1 else 'confirmed_failure_analysis')
    if info['verified_repair'] and info['reward'] == 1:
        tags.append('public_retest_chain_candidate')
    if info['submitted_untested']:
        tags.append('untested_submission')
    if info['regression']:
        tags.append('regression_review')
    if 'INVALID' in info['test_status']:
        tags.append('invalid_public_input')
    return dict(data, uses=tags, final=info['source'], tokens=info['reported_tokens'],
                submitted=info['submitted'], public=info['test_status'])


def combine(rows):
    ids = set()
    counts = defaultdict(Counter)
    sources = defaultdict(list)
    for r in rows:
        require(r['trial'] not in ids, 'Repeated trial')
        ids.add(r['trial'])
        if r.get('final') and r['submitted']:
            sources[r['final']].append(r['trial'])
        c = counts[r['branch']]
        c.update(starts=1, tokens=r['tokens'], binary=int(r['reward'] is not None))
        c.update(r['uses'])
    groups = {r['trial']: r['keep_together'] for r in rows}
    for row in rows:
        if row['origin']:
            require(groups[row['origin']['trial']] == row['keep_together'], 'Split parent')
    for members in sources.values():
        require(len({groups[k] for k in members}) == 1, 'Review identical artifacts in different groups')
    return dict(by_branch=dict(counts), duplicate_files={k:v for k,v in sources.items() if len(v)>1},
                distinct_files=len(sources), rows=rows)


def review(n):
    root = HOME/'paired-study'
    derived = root/'derived'
    main = verify(root,n)
    follow = rebuild(derived)
    require(follow == read(derived/'inventory.json'), 'Unverified extension')
    history = read(HOME/'history-map.json')
    require(history['registry'] == sha(HOME/'registry/index.json'), 'Changed history')
    groups = {k:g for g, ids in history['keep_together'].items() for k in ids}
    links = parents(derived,main['results'])
    rows = []
    for branch, records, directory in [('primary',main['results'].values(),root),
                                       ('adaptive',follow['results'],derived)]:
        for r in records:
            link = None if branch == 'primary' else links[r['task']]
            parent = main['results'][link['trial']] if link else r
            group = groups[parent['task']]
            path = directory/'training'/(r['trial']+'.json')
            missing = not r.get('reviewed',True) or 'receipt' in r
            require(missing != path.exists(), 'Conflicting trial types')
            rows.append(annotate(r, None if missing else read(path), group, r.get('branch',branch), link))
    return dict(schema='cross-model-lineage-v1', primary_checkpoint=sha(root/f'inventory-{n:04d}.json'),
                adaptive_checkpoint=sha(derived/'inventory.json'),
                records=main['records']+len(follow['results']),
                available_tool_trajectories=main['available_tool_trajectories']+len(follow['results'])
                    -follow['totals']['interruptions'],
                scope='Primary and adaptive trials only. Tags overlap. Keep whole groups together. '
                      'Review family and upstream origins before making splits. No reserved results used.',
                **combine(rows))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('count',type=int)
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    result = review(args.count)
    out = HOME/'paired-study'/f'lineage-{args.count:04d}.json'
    if args.write:
        dump(out,result)
    require(read(out) == result, 'Changed selection index')
    print(result['records'], result['available_tool_trajectories'], result['by_branch'])
