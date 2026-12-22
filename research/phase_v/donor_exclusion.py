"""Measure dependence on exposure to either task in a shared-draft pair."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path

from research.phase_iv6.coverage import freeze,require,digest,read
from . import public_selection as p,selection_report as report


def pool():
    eligible = dict(p.archive())
    found = {}
    for stage in ('calibration','development'):
        for path in sorted((p.release.DATA/stage).glob('*/records.jsonl')):
            if path.parent.name.split('-')[0] not in p.catalog.CLOCKED:
                continue
            require(digest(path)==p.v.read(path.parent/'seal.json')['evidence'],'Changed donors')
            for doc in read(path):
                slot = doc['slot']
                t = slot['trial']
                if t in eligible:
                    require(t not in found and doc['submission']==eligible[t] and
                            slot['initial']==p.fingerprint(doc['initial']['target.sv']),'Bad donor')
                    found[t] = (slot['task'],slot['initial'],eligible[t])
    require(eligible.keys()==found.keys() and len(found)==864,'Missing donors')
    return found


def candidates(bank,donors):
    by_interface = defaultdict(dict)
    for t,(task,start,text) in donors.items():
        by_interface[p.interface(text)][t] = (task,start,text)
    for i,s,params in bank.catalog():
        pair = params[-1][0]
        blocked = set(pair['tasks'])
        require(len(blocked)==2 and pair['initial']==s['initial'],'Unbound pair')
        group = p.semantics.key(pair['problems'])
        key = p.interface(params[2])
        for kind in ('initial','pair'):
            # Both sides have the same exclusion set. The policy never observes the target side.
            eligible = [(t,text) for t,(task,initial,text) in by_interface[key].items()
                        if initial!=s['initial'] and (kind=='initial' or task not in blocked)]
            db,sources = p.library(eligible)
            choices = db.get(key,[])
            yield dict(problem=i['key'],group=group,config=i['config'],exclusion=kind,
                       pool=len(eligible),files=len(sources),initial=s['initial'],
                       donors=[sources[p.fingerprint(text)] for text in choices]),i,s,db


def run(prefix):
    bank = p.clocked_entry.qualified()
    for row,i,s,db in candidates(bank,pool()):
        def propose(text):
            return db.get(p.interface(text),[])
        answer = p.run_one(bank,i,s,prefix,propose,3)
        yield dict(row,adaptive=answer)


def audit(rows):
    original = {r['problem']:r for r in report.data('original') if r['source']=='archive'}
    provenance = pool()
    totals = {}
    groups = defaultdict(list)
    for result,(meta,item,slot,db) in zip(rows,candidates(p.clocked_entry.qualified(),provenance),strict=True):
        require(set(result)==set(meta)|{"adaptive"} and meta.items()<=result.items(),'Unexpected population or selection')
        old = original[item['key']]
        require(all(result[k]==old[k] for k in ('initial','group','config')),'Different starting point')
        proposal = [p.fingerprint(t) for texts in db.values() for t in texts] or [slot['initial']]
        require(result['adaptive']['candidates']==proposal,'Candidate mismatch')
        groups[result['exclusion']].append(dict(result,source='archive',first=dict(candidates=proposal)))
        if result['exclusion']=='pair':
            donors = old['donors'][old['adaptive']['candidates'].index(old['adaptive']['answer'])]
            if any('clock_'+provenance[t][0]==slot['task'] for t in donors):
                totals['same_task_selected'] = totals.get('same_task_selected',0)+1
                totals['same_task_correct'] = totals.get('same_task_correct',0)+old['adaptive']['reward']
    for key,group in groups.items():
        scores = report.profile(group,'adaptive')
        scores.update(supported=sum(r['pool']>0 for r in group),
                      changed=sum(r['adaptive']['candidates']!=original[r['problem']]['adaptive']['candidates']
                                  for r in group))
        totals[key] = scores
    return totals


def isolation(root):
    """Join after selection. Never use the verifier or holdout as a search signal."""
    from collections import Counter
    from . import snapshots

    records = list(p.consume.rows(root,snapshots.BOUNDARIES.current,phase='V'))
    index = {r['trial']:r for r in records}
    donors = pool()
    require(len(records)==len(index) and all(index[t]['task']==task and
            index[t]['initial']==start and index[t]['source']==p.fingerprint(text)
            for t,(task,start,text) in donors.items()),'Archive provenance drift')
    by_product = {}
    for name in ('positive_for_review','outside_reserve','outside_panels'):
        chosen = {t for t,r in index.items() if r['eligibility']['positive_for_review']
                  and r['eligibility'][name]}
        files = {index[t]['source'] for t in chosen}
        by_product[name] = dict(trials=len(chosen),files=len(files),
            trial_overlap=len(chosen.intersection(donors)),
            file_overlap=len(files.intersection(index[t]['source'] for t in donors)),
            largest_group=max(Counter(index[t]['joint'] for t in chosen).values(),default=0),
            activities=dict(Counter(index[t]['activity'] for t in chosen)))
    sampled = [index[t] for t in donors]
    require(all(r['joint'] and r['submitted'] for r in sampled),'Missing provenance')
    return dict(root=snapshots.BOUNDARIES.current,donors=len(sampled),
                files=len({r['source'] for r in sampled}),groups=len({r['joint'] for r in sampled}),
                shares_reserved_group=sum(r['eligibility']['shares_reserved_group'] for r in sampled),
                shares_benchmark=sum(r['eligibility']['shares_benchmark'] for r in sampled),
                outcomes=dict(Counter(f"{r['reward']}->{r['current_reward']}" for r in sampled)),
                phase_views=by_product)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',nargs='?',type=Path)
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--joint',type=Path,help='Audit exposure against the revised joint ledger')
    args = parser.parse_args()
    if args.joint:
        require(args.out and not args.prefix,'Provide only a new output and the joint root')
        print(freeze(args.out,[isolation(args.joint)]))
        raise SystemExit
    if args.out:
        require(args.prefix is not None,'Provide an Icarus prefix for a new evaluation')
        print(freeze(args.out,list(run(args.prefix))))
    rows = read(args.out) if args.out else p.consume.authenticated(report.BASE/'exclusions.jsonl',
        'bc01d98b82f3c28c8ea47fcffac7945e80d692b82a64a3065da1aa985d57026b')
    print(audit(rows))
