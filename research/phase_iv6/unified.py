"""Recompute joint provenance, including the public edits made by repeat solvers."""
from collections import Counter, defaultdict
from itertools import chain
from pathlib import Path
import argparse
import json

from research.phase_iv import boundary_audit, budget, delivery
from research.phase_iv5 import inventory, joint, participation, structure, eligibility
from . import calibration, receipts
from .coverage import ROOT, read, require, digest, freeze


def appended(folder, index, pin):
    banned = set(boundary_audit.audit(budget.v.read(budget.ROOT/'display-review.json')).values())
    previous = {r['config']:r['history'] for r in read(ROOT/'original.jsonl')}
    result = receipts.load(folder,index,pin)
    docs = (d for b in read(index) for d in read(folder/b['batch']/'sessions.jsonl'))
    for row,doc in zip(result,docs,strict=True):
        key = row['config']
        slot = doc['slot']
        ref = previous[key][0]
        require(row['trial']==slot['trial'] and key==delivery.configuration(slot,row['file']),
                'Record not bound to a current configuration')
        if row['source'] in banned:
            row = dict(row,candidate=False,exclude=row['exclude']+['line_width_counterexample'],
                       usage=['interaction','historical_score_rejected'])
        sample = next(delivery.joined([(dict(row,parent=slot.get('parent_trial')),doc)]))
        t,r,_,visible,parents = sample
        record = inventory.normalize(t,r,'IV',visible,slot,
                                     doc.get('stop',{}).get('reason',doc['schema']))
        require(record['status']=='current','Unexpected calibration track')
        record.update(phase='IV.6',study_role='calibration',reference_trial=ref)
        # Link the actual public starting condition even when it has no explicit repair parent.
        yield record,(t,r,'IV.6',visible,parents|set(previous[key]))


def reconcile(packages, history, folder, index, pin):
    require(digest(history)==json.loads((ROOT/'intake.json').read_text())['history'],'Wrong prior ledger')
    old = {x['trial']:x for x in read(history)}
    rows, info = inventory.collect(*packages,extra=chain(joint.additions(joint.ROLES),
                                                       appended(folder,index,pin)))
    structure.enrich(rows)
    groups = defaultdict(set)
    for r in rows:
        if r['phase']=='IV.6':
            base = old[r['reference_trial']]
            require(all(base[k]==r[k] for k in ('config','family','initial','spec','verifier',
                                                 'limits','feedback','file','model','provider')),
                    'Incompatible accounting')
            require(r['joint'] and r['inherited'],'Unlinked session')
            for field in ('engineering_object','complexity'):
                if field in base:
                    r[field] = base[field]
            continue
        expected = old[r["trial"]]
        if expected['joint']:
            require(r['joint'],'Lost a previous association')
            groups[expected['joint']].add(r['joint'])
        require(dict(r,joint=expected['joint'])==expected,'Historic fields changed')
    require(set(old)=={r["trial"] for r in rows if r["phase"]!="IV.6"} and all(len(g)==1 for g in groups.values()),'Missing data or weakened isolation')
    keys = {x['trial']:x for x in rows}
    for r in rows:
        if r['phase']=='IV.6':
            require(keys[r['reference_trial']]['joint']==r['joint'],'Disconnected repeat')
    return rows, info


def evidence(rows):
    """These links are a lower bound. No inference from presence of industrial tools."""
    index = {r['trial']:r for r in rows}
    links = defaultdict(list)
    for r in participation.link(rows)['linked']:
        links[r['trial']].extend(r['jobs'])
    if any(r['phase']=='IV.6' for r in rows):
        calibration.cross_check(calibration.DATA,None,False)
        jobs = calibration.DATA/'industrial.jsonl'
        for i,j in enumerate(read(jobs)):
            if j['group']=='vcs-sample1':
                trial = j['title']
                require(index[trial]['submitted'],'Bad industrial sample')
                stage = 'pin response replay' if index[trial]['family']=='pin_atpg' else 'submitted RTL or circuit'
            elif j['group']=='vcs-restart' and j['title'].startswith('submitted-'):
                trial = 'iv6-1-burst-scope-038-B'
                stage = 'restart boundary'
            else:
                continue
            links[trial].append(dict(tool='VCS',stage=stage,file=jobs.name,index=i))
    for r in rows:
        entries = links.get(r['trial'],[])
        yield dict(r,industrial_evidence=sorted({x['tool'] for x in entries}) or ['not linked in panel'],
                   industrial_jobs=entries)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('combined','study','released','history','destination'):
        p.add_argument(k,type=Path)
    p.add_argument('--folder',type=Path,default=calibration.DATA)
    p.add_argument('--index',type=Path)
    p.add_argument('--sha256',default=calibration.INDEX)
    a = p.parse_args()
    packages = (a.combined,a.study,a.released)
    index = a.index or a.folder/'index.jsonl'
    rows,info = reconcile(packages,a.history,a.folder,index,a.sha256)
    dest = a.destination
    dest.mkdir()
    scope,decisions = eligibility.review(rows,info)
    ledger = freeze(dest/'ledger.jsonl',evidence(rows))
    uses = freeze(dest/'eligibility.jsonl',decisions)
    stats = dict(ledger=ledger,uses=uses,scope=scope,index=digest(index),history=digest(a.history),
                 phases=Counter(r['phase'] for r in rows),lineage=info)
    freeze(dest/'manifest.jsonl',[stats])
    print(ledger,stats['phases'])


if __name__=='__main__':
    main()
