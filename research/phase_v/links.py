"""Extend frozen association groups with all edited versions and explicit engineering links."""
from collections import Counter,defaultdict

from research.phase_iv6.coverage import read,require,digest
from research.phase_iv6 import scorecard
from . import history


def load(ledger,index):
    require(digest(ledger)==scorecard.LEDGER and digest(index)==history.PIN,
            'Expected the frozen ledger and material index')
    rows = list(read(ledger))
    docs = {r['trial']:r['edits'] for r in read(index)}
    require(docs.keys()=={r['trial'] for r in rows if r['joint']},'Incomplete history')
    return rows,docs


def connect(rows,versions):
    """Keep prior groups indivisible. Empty templates also count, even across file types."""
    names,owners,by_file = {},{},defaultdict(set)
    roles = defaultdict(Counter)
    prior = Counter()
    def root(x):
        while names[x]!=x:
            names[x] = names[names[x]]
            x = names[x]
        return x
    def union(a,b):
        a,b = sorted([root(a),root(b)])
        names[b] = a
    def assign(t,key):
        if key in owners:
            union(t,owners[key])
        else:
            owners[key] = t
    linked = set()
    for r in rows:
        t = r['trial']
        if t not in versions:
            require(not r.get('joint') and r['phase']!='V','Unindexed versions')
            continue
        require(t not in names,'Repeated trial')
        names[t] = t
        if r['phase']=='V':
            assign(t,('component',r['component']))
            linked.add(r['family'])
        else:
            prior[r['joint']] += 1
            assign(t,('frozen',r['joint']))
        def register(h,kind):
            if h:
                by_file[h].add(t)
                roles[h][kind] += 1
                assign(t,('file',h))
        register(r['initial'],'initial')
        register(r['spec'],'spec')
        for h in versions[t]:
            register(h,'edit')
        if r['submitted']:
            register(r['source'],'submission')
    require(names.keys()==versions.keys(),'Orphan versions')
    for r in rows:
        t = r['trial']
        if t not in names:
            continue
        if r['family'] in linked:
            assign(t,('family',r['family']))
        if r.get('parent_trial') and r['phase']=='V':
            require(r['parent_trial'] in names,'Orphan repair')
            union(t,r['parent_trial'])
    labels = defaultdict(set)
    for r in rows:
        if r.get('joint'):
            labels[root(r['trial'])].add(r['joint'])
    after = Counter()
    split = defaultdict(set)
    for r in rows:
        t = r['trial']
        if t in names:
            if r.get('joint'):
                split[r['joint']].add(root(t))
            cluster = root(t)
            r['joint'] = min(labels[cluster]) if labels[cluster] else 'v/'+cluster
            after[r['joint']] += 1
    require(all(len(s)==1 for s in split.values()),'Weakened predecessor isolation')
    return dict(previous=prior,combined=after,unlinked=len(rows)-sum(after.values()),
                distinct_files=len(by_file),repeated_files=sum(len(g)>1 for g in by_file.values()),
                common=[dict(sha256=h,uses=roles[h],trials=len(by_file[h]))
                        for h in sorted(by_file,key=lambda k:(-len(by_file[k]),k))[:10]])
