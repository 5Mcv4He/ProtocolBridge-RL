"""Offline, matched outcome and first-test audit for the original 444 pairs."""
from collections import Counter, defaultdict
from statistics import mean
from . import report
from .matched import require


def panel(rows):
    pairs = defaultdict(dict)
    for r in rows:
        if r['phase'] != 'primary':
            continue
        pair = pairs[r['condition'],r['trial'].rsplit('-',1)[-1]]
        require(r['provider'] not in pair,'Repeated side')
        pair[r['provider']] = r
    require(len(pairs)==444,'Wrong pair count')
    identities = ('base','limits','spec','initial','verifier','file','runtime',
                  'task','status','activity','origin','family','joint')
    data = []
    for pair in pairs.values():
        require(set(pair)=={'deepseek','qwen'},'Missing side')
        d,q = pair['deepseek'],pair['qwen']
        require(all(d[k]==q[k] for k in identities),'Different contract')
        if d['feedback'] != q['feedback']:
            require(all(x['feedback']=='category' or
                        (x['feedback'] is None and not x['reviewed'] and x['reward'] is None)
                        for x in (d,q)), 'Unexpected feedback drift')
        data.append((d,q))
    outside = [(d,q) for d,q in data if d['status']!='paused']
    return dict(all=compare(data),outside_router_hold=compare(outside),
                complete_traces_outside_hold=compare([(d,q) for d,q in outside
                                                       if d['reviewed'] and q['reviewed']]),
                activities={k:compare([(d,q) for d,q in outside if d['activity']==k])
                            for k in sorted({d['activity'] for d,_ in outside})})


def compare(pairs):
    first = Counter()
    transfer = Counter()
    sources = defaultdict(list)
    sides = {}
    for d,q in pairs:
        first[d['first']+'/'+q['first']] += 1
        delta = int(d['reward']==1)-int(q['reward']==1)
        sources[d['joint']].append(delta)
        key = 'missing' if None in (d['reward'],q['reward']) else (
            'deepseek' if delta>0 else 'qwen' if delta<0 else 'both' if d['reward'] else 'neither')
        transfer[key] += 1
    for g in zip(*pairs):
        c = report.counts(g)
        c.update(requests=sum(x['requests'] for x in g),tests=sum(x['tests'] for x in g),
                 exhausted=sum(x['tests']==x['limits']['tests'] for x in g),
                 interruptions=Counter(x['category'] for x in g if not x['reviewed']),
                 outcomes=Counter(x['category'] for x in g),
                 first={k[0]:report.counts(h) for k,h in report.strata(g,['first']).items()})
        sides[g[0]['provider']] = c
    dc,qc = sides['deepseek'],sides['qwen']
    gap = dc['success']-qc['success']
    return dict(pairs=len(pairs),first=first,outcome=transfer,models=sides,
                isolation_groups=len(sources),group_equal_gap=mean(mean(z) for z in sources.values()),
                missing_extremes=[(gap-qc['null'])/len(pairs),(gap+dc['null'])/len(pairs)])
