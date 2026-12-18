"""Keep all four original starts. No artificial restriction to deletion-only edits."""
from dataclasses import asdict
from itertools import combinations
import json
from . import distance,probes,study
from .audit import require,fingerprint
from .intervention import api,arm

TASK=distance.TASK
BRIEF=('\nRepair the previously rejected sequence in tests.json. You may remove, '
       'add or change rows. Keep the original shortest-sequence objective.\n')


def witness(doc):
    text=doc['submission']
    rows=json.loads(text)
    c,n=probes.contract(doc['initial']['spec.md'],doc['initial']['tests.json'])
    for subset in combinations(rows,n):
        if c.outcome(subset):
            return list(subset)
    # Reuse the first available incoming IDs and explicitly retire the oldest.
    values=[x for op,x,_ in rows if op==1]
    require(len(values)>=c.depth,'No reusable pushes in this source')
    return [[1,x,0] for x in values[:c.depth]]+[[3,0,values[0]]]


def inventory():
    for r,doc in distance.sources('block1'):
        info=distance.analyze(doc)
        require(r['reward']==0 and info['kind']=='behavior','Not a measured miss')
        start=doc['submission']
        files={'spec.md':doc['initial']['spec.md']+BRIEF,'tests.json':start}
        identity=dict(task=TASK,file='tests.json',spec=fingerprint(files['spec.md']),
                      initial=fingerprint(start),parent_trial=r['trial'],parent=r['condition'])
        require(probes.predict(files,start)==('behavior',0) and
                probes.predict(files,json.dumps(witness(doc)))==('pass',1),'Control drift')
        yield dict(identity,condition=api.digest(identity)),files


def slots():
    items=list(inventory())
    require(len({r['initial'] for r,f in items})==len(items)==4,'Incomplete origins')
    return [dict(trial=f'trim-{i:02d}',arm='A',task=TASK,origin=item['parent_trial'],
                 condition=item['condition'],limits=asdict(arm(4,'A')))
            for i,(item,_) in enumerate(items)]


def analyze():
    from .effects import summarize
    source={r['trial']:distance.analyze(doc) for r,doc in distance.sources('block1')}
    rows=study.review(study.ROOT/'trim')
    moves=[]
    for r in rows:
        doc=study.v.read(study.ROOT/'trim'/(r['trial']+'.json'))
        steps=list(probes.tested(doc))
        require(all(s['agree'] for s in steps),'Public diagnosis drift')
        origin=source[r['origin']]
        deleted=None
        obs=distance.analyze(doc) if r['submitted'] else None
        if obs and obs['kind']!='invalid':
            it=iter(json.loads(doc['initial']['tests.json']))
            deleted=all(z in it for z in json.loads(doc['submission']))
        moves.append(dict(trial=r['trial'],origin=r['origin'],start=origin,
                          public=[s['result'] for s in steps],final=obs,only_deleted=deleted))
    return dict(summary=summarize(rows),moves=moves)


if __name__=='__main__':
    print(json.dumps(analyze(),indent=2))
