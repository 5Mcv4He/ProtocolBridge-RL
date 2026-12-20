"""Reconcile every launch at the fixed Phase IV cut and select action-exhaustion cases."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
from statistics import mean
from .coverage import ROOT,catalog,digest,freeze,read,require
from .cycle import DATA,PINS


def ledger(history):
    require(digest(history)==json.loads((ROOT/'intake.json').read_text())['history'],'Changed historical records')
    original = list(read(ROOT/'original.jsonl'))
    index = DATA/'through-2698.jsonl'
    require(digest(index)==PINS[2698] and digest(ROOT/'original.jsonl')==
            json.loads((ROOT/'intake.json').read_text())['files']['original'],'Changed frozen support')
    old = {r['trial']:r for r in read(history)}
    seen = set(old)
    groups = defaultdict(list)
    for b in read(index):
        folder = DATA/b['batch']
        path = folder/'manifest.json'
        require(digest(path)==b['seal'],'Changed manifest')
        head = json.loads(path.read_bytes())
        path = folder/'results.jsonl'
        require(digest(path)==head['results'],'Changed ledger')
        cohort = list(read(path))
        require(len(cohort)==head['counts']['launches'],'Missing launch')
        sessions = folder/'sessions.jsonl'
        require(digest(sessions)==head['sessions'],'Changed session')
        for row,doc in zip(cohort,read(sessions),strict=True):
            require(row['trial']==doc['slot']['trial'] and row['reward']==doc['audit']['reward'],
                    'Trial drift')
            row['stop'] = doc['audit']['stop']
            require(row['trial'] not in seen,'Duplicate trial')
            seen.add(row['trial'])
            groups[row['config']].append(row)
    require(len(seen)==8390+2698 and set(groups)<={r['config'] for r in original},'Changed cohort')
    for cell in original:
        prev = [old[t] for t in cell['history']]
        require(all(r.get('study_role')!='reserved' and r['config']==cell['config'] for r in prev),
                'Reserved or mismatched observations cannot drive planning')
        yield cell,prev,groups[cell['config']]


def per_cell(history):
    for cell,prior,fresh in ledger(history):
        rows = prior+fresh
        done = [r for r in rows if r['reviewed']]
        require(len(done)>=3,'Missing interaction')
        counts = Counter(r['reward'] for r in rows)
        exhausted = all(r['stop']=='action_limit' and not r['submitted'] and
                        r['actions']==20 for r in rows)
        binary = counts[1]+counts[0]
        reason = ('none' if binary else 'action_limit' if exhausted else 'investigate')
        yield dict(**{k:cell[k] for k in ('config','prior','task','family','profile','joint','reserve_overlap')},
                   original=len(prior),added=len(fresh),starts=len(rows),reviewed=len(done),
                   submitted=sum(r['submitted'] for r in rows),binary=binary,correct=counts[1],
                   failed=counts[0],no_grade=counts[None],all_null_cause=reason,
                   trials=[r['trial'] for r in rows],new_tokens=sum(r['tokens'] for r in fresh),
                   forecast=round(mean(r['tokens'] for r in done)))


def schedule(rows):
    """Each repeat rotates the three public-test allowances. No change to stop or reward."""
    selected = [r for r in rows if r['all_null_cause']=='action_limit']
    table = catalog()
    for repeat in range(3):
        group = []
        for j in range(3):
            for i,r in enumerate(selected):
                slot = table[r['config']]['slot']
                require(slot['limits']['tests']==4 and slot['limits']['actions']==20 and
                        slot['limits']['requests']==20,'Unsupported budget')
                tests = (2,4,6)[(repeat+i+j)%3]
                trial = f"allowance-{repeat+1}-{i+1:02d}-{tests}"
                new = dict(slot,trial=trial,limits=dict(slot['limits'],tests=tests))
                group.append((r,new))
        yield group


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('history',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    cells = list(per_cell(args.history))
    plan = [dict(parent=r['config'],trials=r['trials'],profile=r['profile'],
                 expected_tokens=r['forecast'],slot=s) for group in schedule(cells) for r,s in group]
    args.out.mkdir()
    print(freeze(args.out/'cells.jsonl',cells),len(cells))
    for k in ('original','starts','reviewed','binary','all_null_cause'):
        print(k,Counter(r[k] for r in cells))
    print(freeze(args.out/'plan.jsonl',plan),len(plan),sum(p['expected_tokens'] for p in plan))


if __name__=='__main__':
    main()
