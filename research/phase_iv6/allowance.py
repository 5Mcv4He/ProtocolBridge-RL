"""Replay the post-closure study of submission at different public test limits."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean
from research.phase_iv import delivery
from research.phase_iv5 import inventory
from . import exhaustion, receipts, stability
from .coverage import digest, freeze, read, require

PLAN = 'a0ce1e99daa659dcef70fbe9fd45aebf98b231ae63cd16838443ef4715baf329'


def enrolled(history,plan):
    require(digest(plan)==PLAN,'Unexpected allowance plan')
    scheduled = (dict(parent=r['config'],trials=r['trials'],profile=r['profile'],
                      expected_tokens=r['forecast'],slot=s)
                 for group in exhaustion.schedule(list(exhaustion.per_cell(history))) for r,s in group)
    jobs = list(read(plan))
    require(jobs==list(scheduled) and len(jobs)==45,'Incorrect budget intervention')
    return jobs


def rows(root,index,pin,history,seen):
    require(digest(index)==pin,'Changed intervention index')
    jobs = enrolled(history,root/'plan.jsonl')
    batches = list(read(index))
    require(len(batches)==3,'Incomplete intervention')
    for i,entry in enumerate(batches):
        path = root/f'allowance-{i+1}'
        require(entry['batch']==path.name and digest(path/'seal.json')==entry['seal'],'Changed batch')
        seal = json.loads((path/'seal.json').read_text())
        require(digest(path/'records.jsonl')==seal['evidence'],'Changed public data')
        before = len(seen)
        runs = []
        for x,doc in zip(jobs[15*i:15*(i+1)],read(path/'records.jsonl'),strict=True):
            s = x['slot']
            cfg = delivery.configuration(s,doc['task']['deliverable'])
            key = dict(trial=s['trial'],profile=x['profile'],config=cfg)
            r = receipts.verify(doc,key,{cfg:dict(slot=s,profile=x['profile'])},seen)
            require((s['limits']['tests']==4)==(cfg==x['parent']) and r['reviewed'],
                    'Unbound public allowance')
            t,full,_,visible,parents = next(delivery.joined([(dict(r,parent=s.get('parent_trial')),doc)]))
            row = inventory.normalize(t,full,'IV',visible,s,doc.get('stop',{}).get('reason',doc['schema']))
            # New experimental caps do not expand the frozen Phase IV catalog.
            require(row['status']=='current','Intervention lost its current parent')
            row.update(phase='IV.6',study_role='allowance',status='followup',cohort=path.name,
                       reference_trial=x['trials'][0],parent_config=x['parent'])
            runs.append(row)
            yield row,(t,full,'IV.6',visible,parents|set(x['trials']))
        m = stability.rates(runs)
        counts = seal['counts']
        require(len(seen)-before==m['requests']==counts['requests'] and counts['launches']==15
                and all(m[k]==counts[k] for k in ('tokens','submitted'))
                and abs(m['grading_seconds']-counts['grade_s'])<1e-4
                and Counter(str(r['reward']) for r in runs)==counts['rewards'],'Allowance totals differ')


def summarize(items):
    stats = stability.rates(items)
    return dict(stats,tests=sum(r['tests'] for r in items),
                exhausted=sum(r['tests']==r['limits']['tests'] for r in items),
                actions=sum(r['actions'] for r in items),stops=Counter(r['stop'] for r in items))


def contrasts(data):
    """Compare within each parent first. Family deletion is sensitivity, not a CI."""
    keys = sorted({r['parent_config'] for r in data})
    require(len(keys)==5 and len({r['trial'] for r in data})==len(data)==45,'Missing trial')
    detail = []
    for key in keys:
        g = [r for r in data if r['parent_config']==key]
        require(len({r['family'] for r in g})==1 and
                Counter((r['limits']['tests'],r['cohort']) for r in g)==
                Counter((t,f'allowance-{i}') for i in range(1,4) for t in (2,4,6)),
                'Unequal treatment cells')
        detail.append(dict(parent=key,family=g[0]['family'],
                           arms={t:summarize([r for r in g if r['limits']['tests']==t]) for t in (2,4,6)}))
    families = sorted({r['family'] for r in detail})
    require(len(families)>1,'Family deletion would be empty')
    changes = []
    for t in (2,6):
        for k in ('submitted','success'):
            def effect(drop):
                return mean((r['arms'][t][k]-r['arms'][4][k])/3 for r in detail if r['family']!=drop)
            changes.append(dict(tests=t,metric=k,vs_four=effect(None),
                                omit_family={f:effect(f) for f in families}))
    return dict(total=summarize(data),parents=detail,changes=changes,
                by_cap={t:summarize([r for r in data if r['limits']['tests']==t]) for t in (2,4,6)})


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('history','root','index','out'):
        p.add_argument(name,type=Path)
    p.add_argument('--sha256',required=True)
    a = p.parse_args()
    data = [r for r,_ in rows(a.root,a.index,a.sha256,a.history,set())]
    report = contrasts(data)
    a.out.mkdir()
    ledger = freeze(a.out/'trials.jsonl',data)
    freeze(a.out/'summary.jsonl',[dict(report,plan=PLAN,receipts=a.sha256,ledger=ledger)])
    for t,r in report['by_cap'].items():
        print(t,{k:r[k] for k in ('submitted','success','binary','tokens','tests','exhausted')})
