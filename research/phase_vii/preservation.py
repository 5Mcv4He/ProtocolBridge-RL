"""When is a limited pin rubric blind? Unanimous historical positives are proxies, not truth."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

from research.phase_vi.assets import pin, require
from research.phase_vi.clocked import ports, WORDS
from research.phase_vi.factory import identity
from research.phase_vi.pipeline import read, write, database


def turnover(old, new):
    fixed, broken = old-new, new-old
    return dict(before=len(old), after=len(new), fixed=len(fixed), broken=len(broken),
                first_removed=bool(old) and min(old) in fixed,
                moved=bool(fixed and broken), unchanged=old==new)


def audit(db, traces, ledger, folder):
    index = {r['key']:r for r in read(ledger)}
    cache = {}
    counts = Counter()
    for _,_,_,_,h in read(traces/'selection.json')['rows']:
        entry = read(traces/'results'/(h+'.json'))
        counts[entry['status']] += 1
        if entry['status'] != 'resolved':
            continue
        src, = db.execute('select content from blob where sha=?',(h,)).fetchone()
        sig = ports(src)
        data = entry['values']
        require(pin(src)==entry['sha']==h and len(data)==len(WORDS) and
                identity([sig, WORDS, data])==entry['signature'], 'Measurement drift')
        cache[h] = (identity(sig), tuple(data))
    participants = defaultdict(list)
    anchors = defaultdict(set)
    for k,f,c,role,step,h in db.execute('select id,family,contract,kind,step,sha from session '
                                        'join revision using(id) order by id,step'):
        if k not in index:
            continue
        r = index[k]
        eligible = h in cache and c
        group = (c, cache[h][0]) if eligible else None
        if role != 'submission':
            participants[k].append((step,h,group))
        elif group and r['current']==1 and r['state']!='paused':
            anchors[group].add(h)
    consensus = {}
    for g, refs in anchors.items():
        if len(refs)<2:
            continue
        obs = {cache[h][1] for h in refs}
        if len(obs)==1:
            consensus[g] = obs.pop()
    def errors(h, g):
        return {i for i,(a,b) in enumerate(zip(cache[h][1],consensus[g],strict=True)) if a!=b}
    finals, edits = [], []
    for k, history in participants.items():
        r = index[k]
        if r['submitted'] and r['reward']==0:
            _,h,g = history[-1]
            require(r['final']==h,'Wrong final version')
            if g in consensus:
                miss = sorted(errors(h,g))
                finals.append(dict(key=k,family=r['family'],category=r['category'],
                                   group=identity(g),sha=h,errors=miss))
        for (_, a, g), (step,b,h) in zip(history,history[1:]):
            if g != h or g not in consensus or a==b or a in anchors[g] or b in anchors[g]:
                continue
            old,new = errors(a,g), errors(b,g)
            edits.append(dict(key=k,family=r['family'],step=step,group=identity(g),a=a,b=b,
                              **turnover(old,new)))
    summary = dict(observed=counts, two_positives=sum(len(x)>1 for x in anchors.values()),
                   unanimous=len(consensus),failed=len(finals),unique_failed=len({x['sha'] for x in finals}),
                   blind=sum(not x['errors'] for x in finals),
                   blind_categories=Counter(x['category'] for x in finals if not x['errors']),
                   edits=len(edits), distinct_edits=len({(x['a'],x['b']) for x in edits}),
                   moved=sum(x['moved'] for x in edits), unchanged=sum(x['unchanged'] for x in edits),
                   first_removed=sum(x['first_removed'] for x in edits),
                   first_and_broken=sum(bool(x['first_removed'] and x['broken']) for x in edits))
    for name,data in [('summary',summary),('finals',finals),('edits',edits),
                      ('references',{identity(g):sorted(anchors[g]) for g in consensus})]:
        write(folder/(name+'.json'),data)
    print(summary)


if __name__=='__main__':
    with database(Path(sys.argv[1])) as db:
        audit(db, *map(Path, sys.argv[2:]))
