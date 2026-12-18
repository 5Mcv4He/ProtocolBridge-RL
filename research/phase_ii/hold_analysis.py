"""Compare only tested or submitted timing files. Recompute errors from the public endpoint table."""
from collections import Counter
import json

from . import hold,study,effects
from .report import buckets
from .audit import require,fingerprint


def fields(spec,text):
    try:
        values=hold.parse(spec,text,False)
    except ValueError:
        return None
    return hold.mismatches(hold.boundary(spec),values)


def trace(data):
    current=data['initial']['constraints.json']
    spec=data['initial']['spec.md']
    start=fields(spec,current)
    require(start==['y.min','z.min'],'Not a matched starting file')
    steps=[]
    for item in data['trace']:
        if not item['executed']:
            continue
        a=item['action']
        if a['tool']=='edit':
            current=a['content']
            continue
        if a['tool'] not in ('test','submit'):
            continue
        n=item['action_index']
        r=data['terminal'] if a['tool']=='submit' else data['public'][f'public-{n:02d}']
        errors=fields(spec,current)
        require(fingerprint(current)==r['source_sha256'] and
                ((errors is None and r['category']=='invalid_submission' and r['reward'] is None)
                 or (errors is not None and r['verification_complete'] and r['reward']==int(not errors))),
                'Budget disagrees with tool evidence')
        steps.append(dict(action=n,event=a['tool'],miss=errors,source=r['source_sha256'],
                          extra=sorted(set(errors)-set(start)) if errors is not None else None))
    return steps


def report(cohort='hold'):
    require(cohort in ('hold','focus'),'Unknown study')
    root=study.ROOT/cohort
    rows=study.review(root)
    steps={r['trial']:trace(study.v.read(root/(r['trial']+'.json'))) for r in rows}
    cells={}
    for origin,group in buckets(rows,'origin').items():
        for hint,pair in buckets(group,'hint' if cohort=='hold' else 'localized').items():
            require(len(pair)==2 and {z['repeat'] for z in pair}=={0,1},'Missing repetition')
            submitted=[s for r in pair for s in steps[r['trial']] if s['event']=='submit']
            cells[origin+(('-guided' if cohort=='hold' else '-localized') if hint else '-original')]=dict(
                summary=effects.summarize(pair),
                new_misses=sum(bool(x['extra']) for x in submitted),
                invalid=sum(x['miss'] is None for x in submitted),
                missed_fields=Counter(k for x in submitted for k in x['miss'] or []))
    return dict(cells=cells,steps=steps,summary=effects.summarize(rows))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cohort',nargs='?',default='hold',choices=('hold','focus'))
    print(json.dumps(report(p.parse_args().cohort),indent=2))
