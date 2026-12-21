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


def reconcile(packages, history, folder, index, pin, wide=None, field=None, allowance=None, serial=False, continuation=None, earlier=None):
    require(digest(history)==json.loads((ROOT/'intake.json').read_text())['history'],'Wrong prior ledger')
    old = {x['trial']:x for x in read(history)}
    extra = ()
    if wide or field or allowance or serial:
        from .panel_rows import rows as load_windows
        seen = set()
        for entry in read(index):
            for doc in read(folder/entry['batch']/'sessions.jsonl'):
                for call in doc['calls']:
                    rid = call['response']['id']
                    require(rid not in seen,'Duplicate request')
                    seen.add(rid)
        if wide:
            extra = load_windows(*wide,seen)
        if field:
            from .field import rows as load_field
            for group in field:
                extra = chain(extra,load_field(*group[:3],seen,old))
        if allowance:
            from .allowance import rows as load_change
            extra = chain(extra,load_change(*allowance,history,seen))
        if continuation:
            from .continuation import append
            require(wide and allowance,'Missing prior panels')
            extra = append(extra,old,seen,*continuation)
        if earlier:
            from .earlier_check import append as append_earlier
            require(wide,'Missing Standard for early comparison')
            extra = append_earlier(extra,old,seen,*earlier)
        if serial:
            from .serial_panel import rows as load_serial
            extra = chain(extra,load_serial(old,seen))
    rows, info = inventory.collect(*packages,extra=chain(joint.additions(joint.ROLES),
                                                       appended(folder,index,pin),extra))
    structure.enrich(rows)
    groups = defaultdict(set)
    for r in rows:
        if r['phase']=='IV.6':
            if r['study_role']=='role_comparison':
                require(r['joint'],'Unlinked new design')
                continue
            base = old[r['reference_trial']]
            if r['study_role']=='serial_observation':
                require(r['base']==base['task'] and r['family']==base['family'] and
                        r['joint'] and r['inherited']==base['inherited'],'Lost serial parent')
                continue
            if r['study_role']=='allowance':
                require(base['config']==r['parent_config'] and r['joint'] and r['inherited']
                        and all(base[k]==r[k] for k in ('family','initial','spec','verifier','feedback',
                                                        'file','provider','model'))
                        and dict(base['limits'],tests=r['limits']['tests'])==r['limits'],
                        'Additional changes beyond test cap')
                continue
            if r['study_role']=='field_calibration':
                require(base['config']==r['condition']!=r['config'] and r['joint'] and r['inherited']
                        and all(base[k]==r[k] for k in ('family','initial','spec','verifier','feedback','file')),
                        'Bad historical renewal link')
                continue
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
            if r['study_role']=='role_comparison':
                continue
            require(keys[r['reference_trial']]['joint']==r['joint'],'Disconnected repeat')
    return rows, info


def evidence(rows,field=None):
    """These links are a lower bound. No inference from presence of industrial tools."""
    index = {r['trial']:r for r in rows}
    links = defaultdict(list)
    if field:
        from .field import industrial
        for group in field:
            for trial,job in industrial(*group):
                require(index[trial]['study_role']=='field_calibration' and
                        (job['stage']!='live terminal' or index[trial]['source']==job['source']),
                        'Industrial evaluation on different candidate')
                links[trial].append(job)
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
        from . import checkpoint
        path = calibration.DATA/'second.jsonl'
        require(digest(path)==checkpoint.SAMPLE,'Changed second sample receipts')
        cut = calibration.DATA/'through-0878.jsonl'
        require(digest(cut)==checkpoint.PIN,'Changed selection frame')
        verified = {}
        for b in read(cut):
            d = calibration.DATA/b['batch']
            require(digest(d/'manifest.json')==b['seal'] and
                    digest(d/'results.jsonl')==json.loads((d/'manifest.json').read_text())['results'],
                    'Unbound selection inputs')
            verified.update((r['trial'],r) for r in read(d/'results.jsonl'))
        for i,j in enumerate(read(path)):
            trial = j['title']
            if trial not in index:
                continue
            row = index[trial]
            require(row['phase']=='IV.6' and row['submitted'] and row['reward'] in (0,1),
                    'Bad sample identity')
            pattern = row['family']=='pin_atpg'
            require(verified[trial]['source']==row['source'] and verified[trial]['reward']==row['reward']
                    and j['observation']['status']==('pass' if pattern or row['reward'] else 'counterexample'),
                    'Inconsistent observation')
            links[trial].append(dict(tool='VCS',file=path.name,index=i,
                                     stage='pin response replay' if pattern else 'submitted RTL or circuit'))
    from . import radio_review
    path = ROOT/'radio.jsonl'
    require(digest(path)==radio_review.PIN,'Changed RFFE checks')
    for i,j in enumerate(read(path)):
        if not j['original']:
            continue
        trial = j['case']
        row = index[trial]
        require(row['source']==j['industrial']['source'] and row['category']==j['original']
                and row['submitted'] and row['reward']==0,'Wrong RFFE source or grade')
        tools = ['VCS'] if j['original']=='compile_error' else ['VCS','RFFE VIP']
        links[trial].extend(dict(tool=tool,stage='RFFE compile' if len(tools)==1 else 'RFFE readback',
                                 file=path.name,index=i) for tool in tools)
    from . import serial_review
    path = ROOT/'serial.jsonl'
    require(digest(path)==serial_review.PIN,'Changed serial rechecks')
    for i,j in enumerate(read(path)):
        if not j['original']:
            continue
        trial = j['case']
        row, obs = index[trial], j['industrial']
        require(row['task']==obs['task'] and row['source']==obs['source']
                and row['category']==j['original']==obs['category']
                and row['submitted'] and row['reward']==obs['reward'], 'Unbound serial recheck')
        protocol = 'SWD' if row['task']==serial_review.debug.TASK else 'I2C'
        links[trial].extend(dict(tool=tool,stage=protocol+' terminal recheck',file=path.name,index=i)
                            for tool in ('VCS',protocol+' VIP'))
    from . import bridge_review
    for name,stage in [('handoff','AHB word handoff'),('lanes','AHB byte lanes'),
                       ('setup','AHB address pins')]:
        for i,j in enumerate(bridge_review.load(name)):
            trial = j['case']
            if not trial.startswith(('deepseek-','qwen-')):
                continue
            row = index[trial]
            require(row['submitted'] and row['source']==j['source'] and row['phase']=='primary'
                    and row['family']=='finite_ahb_apb_v1','Unbound AHB observation')
            if name=='handoff':
                require(row['reward']==j['original'] and row['task']==j['task'],'Changed original grade')
                if j['industrial']['gap']['exit']==124:
                    links[trial].append(dict(tool='VCS',stage='AHB timeout',file=name+'.jsonl',index=i))
                    continue
            links[trial].append(dict(tool='VCS',stage=stage,file=name+'.jsonl',index=i))
    if any(r.get('study_role')=='role_comparison' and r['phase']=='IV.6' for r in rows):
        from . import window_review
        for i,j in enumerate(window_review.load('check-wide')):
            trial = j['title']
            if trial not in index:
                continue
            row = index[trial]
            require(row['submitted'] and row['reward'] is not None,'No binary delivery')
            if j['tool']=='UART VIP':
                require(row['source']==j['source'] and row['reward']==j['reward'],'Unbound TX sample')
                tools = ['VCS','UART VIP']
                stage = 'UART TX terminal recheck'
            else:
                require(j['opened']['status']==('pass' if row['reward'] else 'counterexample'),
                        'Changed open outcome')
                tools = ['VCS']
                stage = ('compile rejection' if j['compile_exit'] else
                         'different first event' if j['opened']!=j['industrial'] else 'matched event')
            links[trial].extend(dict(tool=tool,stage=stage,file='windows/check-wide.jsonl',index=i)
                                for tool in tools)
    if any(r.get('study_role')=='early_calibration' for r in rows):
        from .followup_checks import links as followups
        for trial,job in followups(rows):
            links[trial].append(job)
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
    p.add_argument('--wide',nargs=3,metavar=('DIRECTORY','INDEX','SHA256'))
    p.add_argument('--allowance',nargs=3,metavar=('DIRECTORY','INDEX','SHA256'))
    p.add_argument('--field',nargs=5,action='append',default=[],
                   metavar=('DIRECTORY','INDEX','SHA256','JOBS','JOBS_SHA256'))
    p.add_argument('--serial',action='store_true')
    p.add_argument('--release',action='store_true',help='Use every cohort in the published release')
    a = p.parse_args()
    if a.release:
        require(not (a.index or a.wide or a.allowance or a.field or a.serial)
                and a.folder==calibration.DATA and a.sha256==calibration.INDEX,'Conflicting release options')
        from .pinned import release
        release(a)
    packages = (a.combined,a.study,a.released)
    index = a.index or a.folder/'index.jsonl'
    wide = (Path(a.wide[0]),Path(a.wide[1]),a.wide[2]) if a.wide else None
    field = [(Path(r),Path(i),s,Path(j),d) for r,i,s,j,d in a.field]
    cap = (Path(a.allowance[0]),Path(a.allowance[1]),a.allowance[2]) if a.allowance else None
    extension = getattr(a,'continuation',None)
    earlier = getattr(a,'earlier',None)
    rows,info = reconcile(packages,a.history,a.folder,index,a.sha256,wide,field,cap,a.serial,extension,earlier)
    dest = a.destination
    dest.mkdir()
    scope,decisions = eligibility.review(rows,info)
    ledger = freeze(dest/'ledger.jsonl',evidence(rows,field))
    uses = freeze(dest/'eligibility.jsonl',decisions)
    stats = dict(ledger=ledger,uses=uses,scope=scope,index=digest(index),history=digest(a.history),
                 phases=Counter(r['phase'] for r in rows),lineage=info)
    if wide:
        stats['panel_index'] = wide[2]
    if cap:
        stats['allowance_index'] = cap[2]
    if field:
        stats['field_index'] = [dict(index=g[2],jobs=g[4]) for g in field]
    if earlier:
        stats['earlier_index'] = earlier[1]
    if extension:
        stats['extension_index'] = extension[1]
    if a.serial:
        from .serial_panel import PIN
        stats['serial_index'] = PIN
    freeze(dest/'manifest.jsonl',[stats])
    if a.release:
        from .delivery import publish
        publish(dest,dest/'audit',ledger)
    print(ledger,stats['phases'])


if __name__=='__main__':
    main()
