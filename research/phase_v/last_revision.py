"""Offline review of the final edited file when no submission was received."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,require
from . import catalog,consume,diagnostic,registry


def conditions():
    from . import contrast_entry,contrast_fixed,contrast_long,contrast_order,maintenance
    main = {row['config']:row for row in catalog.extended_inventory()}
    panels = diagnostic.register()
    for k in ('channels','adaptive','responses','stereo','search','samples','common','split',
              'scope','compact','support','stopping','capture','collector','host','queue_budget'):
        panels.update(diagnostic.register(**{k:True}))
    for bank in (contrast_entry.STUDY,contrast_fixed.FIXED,contrast_long.LONG,
                 contrast_order.LAST,maintenance.REVIEW):
        for item,slot,p in bank.catalog():
            panels[item['config']] = (bank,item,slot,p)
    return main,panels


def score(row,slot,edit,conditions,prefix):
    main,panels = conditions
    key = row['config']
    case = main.get(key)
    expected = case if case else panels[key][2]
    require(all(slot[f]==expected[f] for f in ('task','initial','verifier','spec','limits')),
            'Different problem or limits')
    name = case['file'] if case else panels[key][1]['file']
    require(name==Path(name).name,'Invalid deliverable')
    with TemporaryDirectory() as temp:
        root = Path(temp)
        src = root/name
        src.write_bytes(edit['action']['content'].encode())
        pin = edit['observation']['source_sha256']
        require(digest(src)==pin,'Candidate mismatch')
        if case:
            result = catalog.operate(case,root/'result',src,prefix)
        else:
            _,_,grader,replay = diagnostic.binding(panels[key],root/'input',prefix)
            result = grader.grade(src,root/'result','terminal')
            require(result==replay(grader,root/'result','terminal',pin),'Replay mismatch')
        require(digest(src)==pin,'Edited draft')
        return dict(off_terminal=result['reward'],category=result['category'])


def inputs(*,skip=()):
    selected = {row['trial']:row for row in registry.unsubmitted(latest='queue')}
    for group in registry.batches('queue')[1]:
        if not any(data[0] in selected for data in group['rows']):
            continue
        for doc in consume.authenticated(registry.ROOT/group['file'],group['sha256']):
            slot = doc['slot']
            key = slot['trial']
            if key not in selected:
                continue
            row = selected.pop(key)
            if key in skip:
                continue
            edits = [e for e in doc['trace'] if e['executed'] and e['action']['tool']=='edit'
                     and e['observation'].get('status')=='EDITED']
            if not edits:
                yield dict(row,excluded='no_edit'),slot,None
                continue
            edit = edits[-1]
            pin = edit['observation']['source_sha256']
            require(pin==registry.fingerprint(edit['action']['content']),'Changed edit')
            tests = [e for e in doc['trace'] if e['executed'] and e['action']['tool']=='test'
                     and e['observation'].get('source_sha256')==pin and
                     e['observation'].get('status') in ('PASS','FAIL','INVALID')]
            row.update(source=pin,action=edit['action_index'],tested=bool(tests),
                       informed=any(t['observation_delivered'] for t in tests))
            yield row,slot,edit
    require(not selected,'Missing trial')


def evaluate(prefix,*,skip=()):
    index = conditions()
    for row,slot,edit in inputs(skip=skip):
        if edit is None:
            yield row
        elif row['study']=='repeat':
            yield dict(row,excluded='industrial')
        else:
            try:
                grade = score(row,slot,edit,index,prefix)
            except ValueError as exc:
                if str(exc) not in ('Inconclusive simulation','Inconclusive radio simulation'):
                    raise
                grade = dict(excluded='inconclusive_simulation')
            yield dict(row,**grade)


ROOT = registry.ROOT/'unsubmitted'
PIN = '5a7fd1dfb73d416d62a2a75cd3356483f5ba105a3d9ab53f4916208aaf84804f'
INDUSTRIAL = 'df42d02266a42480a4d2f7a770f7a0a88fbc0acd1624978d1f2933940ffa3cdb'


def compare(snapshot,measured):
    for ref,new in zip(snapshot,measured,strict=True):
        require(ref==new,'Last revision mismatch: '+ref['trial'])


def reviewed():
    """Confirm input identity and attach only evidence that refers to that revision."""
    evidence = {r['trial']:r for r in consume.authenticated(ROOT/'industry.jsonl',INDUSTRIAL)}
    archive = consume.authenticated(ROOT/'reviews.jsonl',PIN)
    for (item,slot,edit),r in zip(inputs(),archive,strict=True):
        require(item.items()<=r.items(),'Different final edit')
        if r.get('excluded')=='industrial':
            stamp = evidence.pop(item['trial'])
            require(stamp['task']==slot['task'] and stamp['source']==item['source']
                    and stamp['verifier']==slot['verifier'] and stamp['action']==item['action']
                    and stamp['logs'] and stamp['total_seconds']>0,'Wrong industrial draft')
            yield dict(item,off_terminal=stamp['off_terminal'],category=stamp['category'],industry=True)
        else:
            require(('off_terminal' in r)!=('excluded' in r),'Ambiguous review')
            yield r
    require(not evidence,'Unexpected industrial evidence')


def summary(rows):
    items = list(rows)
    return dict(n=len(items),stop=Counter(r['stop'] for r in items),
                limit=Counter(r['last_tool'] for r in items if r['stop']=='action_limit'),
                public_pass=sum(r['any_pass'] for r in items),
                received_pass=sum(r['seen_pass'] for r in items),
                outcomes=Counter(r.get('excluded',{0:'fail',1:'pass',None:'null'}[r.get('off_terminal')]) for r in items),
                categories=Counter(r['category'] for r in items if 'category' in r),
                passing_by_stop=Counter(r['stop'] for r in items if r.get('off_terminal')==1),
                passing_by_family=Counter(r['family'] for r in items if r.get('off_terminal')==1),
                passing_final_test=Counter('seen' if r['informed'] else 'run_only' if r['tested'] else 'not_run'
                                           for r in items if r.get('off_terminal')==1))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--replay',type=Path,metavar='ICARUS_PREFIX')
    cli.add_argument('--rows',action='store_true')
    args = cli.parse_args()
    if args.replay:
        compare(consume.authenticated(ROOT/'reviews.jsonl',PIN),evaluate(args.replay))
    items = list(reviewed())
    if args.rows:
        for item in items:
            print(json.dumps(item))
    else:
        print(json.dumps(summary(items),indent=2))
