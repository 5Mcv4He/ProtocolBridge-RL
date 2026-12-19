"""Predefined contrasts on adjacent pattern sets; no selection from reserve outcomes."""
from collections import Counter
import json
from . import distance,maps,study,report
from .matched import require,fingerprint


def deletions():
    """Perform the same single deletion on both starts, without a search on the second."""
    for info,p,text,answer in distance.inputs():
        pair,arm = info['pair'],info['distance']
        easy = json.loads(distance.screens()[p.name][pair][0])
        omit, = [i for i,x in enumerate(easy) if x not in answer]
        words = json.loads(text)
        words.pop(omit)
        source = json.dumps(words)
        yield dict(task=p.name,trial=pair+'-'+arm,source=fingerprint(source),
                   reward=int(arm=='delete_possible'),activity='compact'),source


def analyze(items):
    rows = []
    groups = {}
    for r,d in items:
        s = d['slot']
        arm = s['distance']+'/'+s['policy']
        bucket = groups.setdefault(arm,Counter())
        bucket.update(maps.inspect(d))
        if r['reward']==1:
            start = set(json.loads(d['initial']['patterns.json']))
            new = set(json.loads(d['submission']))-start
            require(new or s['distance']=='delete_possible','Contradiction')
            bucket['introduced_new_patterns'] += bool(new)
        rows.append(dict(r,arm=arm,family=s['task'],task=s['pair'],
                         spec=s['spec'],judge=s['verifier']))
    arms = ['delete_possible/class','delete_possible/fault_map',
            'replacement_needed/class','replacement_needed/fault_map']
    pairs = report.strata(rows,['task'])
    require(len(pairs)==10 and all(
        Counter(x['arm'] for x in g)==Counter(arms*5)
        and len({(x['spec'],x['judge'],str(sorted(x['limits'].items()))) for x in g})==1
        for g in pairs.values()),'Wrong matching or incomplete experiment')
    return dict(paths=groups,arms={k[0]:study.describe(g) for k,g in report.strata(rows,['arm']).items()},
                by_circuit={name:study.difference(rows,'arm',dict(zip(arms,w,strict=True)))
                            for name,w in [('replacement',(-.5,-.5,.5,.5)),
                                           ('map',(-.5,.5,-.5,.5)),('interaction',(1,-1,-1,1))]})
