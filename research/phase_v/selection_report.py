"""Audit fixed choices, public interventions and before/after responses separately."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
import json
from pathlib import Path

from research.phase_iv6.coverage import require
from . import consume,selection_review as review,neutral_bridge as bridge,first_edit,change_review
from .public_selection import release

BASE = release.DATA/'selection'
PINS = {
    'original':'aeddfc89c09b01844d9f72af2690d674bd6bb800a5f89fca37f0c1b50dca7590',
    'common':'23531b62a7947957d44690eaa7486b3d84f8b6719faeb7e943371466b1d63418',
    'controls':'03ab4491f0ae8959d646456f19dd96a23681565a5b9b0f4bb94a53063f0d5b1d',
    'industrial':'8f2a9e6c07551f21dbb5e8aba97e89935c0610778c7259b9dc37aa9782589718',
    'revision':'749633651a3bfc1eb0a3cba5363e95d2515869f0629248a3c80bf751269767d9',
    'bridge':'d665d1502d239e4e37910866557d927dfa4dcd2de0ce41cf7a563dc86b00853b',
    'saved':'6e0e8573473d97c4add3905557e9c5620f9d41990f2c82f171b5f34a34c30787',
    'first':'91ca32c49439cfb22ac60ee96d1d429d2a68465672762c133c90552792d73b38'
}


def data(name):
    return list(consume.authenticated(BASE/(name+'.jsonl'),PINS[name]))


def profile(rows,kind):
    groups = defaultdict(list)
    scores = Counter()
    for row in rows:
        r = row[kind]
        choices,tests = r['candidates'],r['tests']
        require(choices==row['first']['candidates'] and 1<=len(choices)<=3,'Changed ranking')
        require(set(tests)<={'PASS','FAIL'} and 'PASS' not in tests[:-1],'Bad test sequence')
        hit = 'PASS' in tests
        index = len(tests)-1 if hit else 0
        require(choices[index]==r['answer'] and (not tests if kind=='first' else
                hit or len(tests)==len(choices)),'Wrong candidate')
        require(r['reward'] in (0,1) and (r['reward']==1)==(r['category']=='pass'),'Unexpected null')
        groups[row['group']].append(r)
        scores['n'] += 1
        scores['tests'] += len(tests)
        scores['public_pass'] += hit
        scores['public_pass_failed_terminal'] += hit and r['reward']==0
        scores['correct'] += r['reward']
    scores['groups'] = len(groups)
    for group in groups.values():
        require(len(group)==(2 if rows[0]['source']=='archive' else 3) and
                len({tuple(x['candidates']) for x in group})==1,'Asymmetric choice set')
        if kind!='adaptive':
            require(len({x['answer'] for x in group})==1 and sum(x['reward'] for x in group)<=1,
                    'Ambiguous or disclosed rule')
        scores['all_correct'] += all(x['reward']==1 for x in group)
    return dict(scores)


def experiment():
    joined = []
    seen = set()
    for row,paired in zip(data('original'),data('common'),strict=True):
        require(row['problem'] not in seen and row['problem']==paired['problem'] and
                row['config']==paired['config']!=paired['contrast'],'Stale pair')
        joined.append(dict(row,common=paired['common']))
        seen.add(row['problem'])
    result = {}
    for label,n in [('archive',124),('grammar',48)]:
        sub = [x for x in joined if x['source']==label]
        require(len(sub)==n,'Wrong enrollment')
        result[label] = {k:profile(sub,k) for k in ('first','adaptive','common')}
    return result


def history(rows):
    reference = {r['trial']:r for r in consume.authenticated(
        release.DATA/'results'/'rule-response.jsonl',change_review.PIN)}
    require(len({r['trial'] for r in rows})==len(rows)==648,'Changed history')
    for row in rows:
        r = reference.pop(row['trial'],None)
        if r:
            require(row['final']['source']==r['source'] and row['final']['checks']==r['checks'] and
                    row['final']['response']==r['classification'],'Different historical probe result')
    require(not reference,'Missing historical cross-check')
    result = {}
    for name,sub in [('assigned',rows),('before_feedback',[r for r in rows if r['first_action'] is not None
                  and not r['prior_test']]),('comparable',[r for r in rows if r['first_action'] is not None
                  and not r['prior_test'] and r['final']['source']])]:
        counts = first_edit.report(sub)
        counts['change'] = {'/'.join(k):v for k,v in counts['change'].items()}
        result[name] = counts
    pairs = list(zip(rows[::2],rows[1::2],strict=True))
    require(all(a['side']==0 and b['side']==1 and a['family']==b['family'] and
                a['round']==b['round'] and a['origin']==b['origin'] for a,b in pairs),'Unpaired')
    pairs = [(a,b) for a,b in pairs if all(x['first_action'] and not x['prior_test'] for x in (a,b))]
    result['before_feedback_pairs'] = {}
    for origin in ('design','scaffold'):
        items = [(a,b) for a,b in pairs if a['origin']==origin]
        result['before_feedback_pairs'][origin] = dict(n=len(items),**{
            k:sum(a[k]['response']==b[k]['response']=='own' for a,b in items)
            for k in ('first','final')})
    return result


def restorations():
    from .last_passing import decisions
    from .public_selection import fingerprint
    trials = {r['trial']:r for r in data('saved')}
    counts = Counter()
    for slot,state,saved,end in decisions():
        counts[state] += 1
        if state in ('changed','unsubmitted'):
            r = trials.pop(slot['trial'])
            require(r['state']==state and r['task']==slot['task'] and
                    r['prior']['source']==fingerprint(saved[1]) and r['action']==saved[0] and
                    (r['final'] is None if end is None else r['final']['source']==fingerprint(end)),
                    'Unbound inspection')
            counts['prior_correct'] += r['prior']['reward']==1
            if end is not None:
                counts['now_incorrect'] += r['final']['reward']==0
    require(not trials,'Spurious history')
    return counts


def check(prefix):
    for (info,_,_),r in zip(review.jobs(data('original'),prefix),data('industrial'),strict=True):
        require(all(r[k]==x for k,x in info.items() if k!='expect')
                and r['observation']==review.policy.semantics.key(info['expect']),'Different failure')
    for (info,_,_),r in zip(bridge.jobs(prefix),data('bridge'),strict=True):
        require(info.items()<=r.items() and bridge.observation(r)==info['expect'] and
                r['compile_exit']==r['run_exit']==0,'Changed bridge exercise')
    require(list(bridge.compare(prefix))==data('revision'),'Changed retrieval')


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    if args.prefix:
        check(args.prefix)
    report = dict(selection=experiment(),edits=history(data('first')),restorations=restorations())
    print(json.dumps(report,indent=2,sort_keys=True))
