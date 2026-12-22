"""Reconstruct exact service cells below the inherited three-interaction threshold."""
from collections import defaultdict
from research.phase_iv6 import field, matrix, scorecard
from research.phase_iv6.coverage import read,digest,require


def cells(rows):
    active = matrix.current_configs(rows)
    match = lambda k:matrix.ALIASES.get(k,k)
    membership = defaultdict(list)
    for r in matrix.requirements():
        for f in r['families']:
            membership[f,match(r['activity'])].append(r['id'])
    groups = defaultdict(list)
    for row in rows:
        if row.get('config') not in active or row['status'] in ('paused','archived') or row.get('study_role')=='reserved':
            continue
        for req in membership[row['family'],match(row['activity'])]:
            groups[req,row['config'],row.get('provider'),row.get('model')].append(row)
    weak = {}
    for (req,k,api,model),pool in sorted(groups.items()):
        n = sum(bool(r.get('reviewed')) for r in pool)
        if n>=3:
            continue
        row = pool[0]
        key = (k,api,model)
        scope = row['cohort'].split('-')[0] if row.get('study_role')=='field_calibration' else 'open'
        obs = sorted(r['trial'] for r in pool)
        missing = weak.setdefault(key,dict(config=k,provider=api,model=model,completed=n,needed=3-n,
            trials=obs,scope=scope,task=row['task'],family=row['family'],requirements=[]))
        require((missing['trials'],missing['scope'])==(obs,scope),'Crossed service cohorts')
        missing['requirements'].append(req)
    return list(weak.values())


def freeze_scope(ledger):
    require(digest(ledger)==scorecard.LEDGER,'Frozen legacy ledger required')
    rows = cells(list(read(ledger)))
    require(len(rows)==107 and len({r['config'] for r in rows})==107 and
            len({s for r in rows for s in r['requirements']})==25 and
            all(r['needed']==1 and r['model']=='deepseek-flash' and r['provider']=='deepseek'
                for r in rows),'Unexpected deficit population')
    return rows


def enrollment(rows,scope):
    makers = dict(site=field.retirement.cases,activity=field.activities.cases,
                  finite=lambda:field.finite.controls()[0],material=field.material.cases)
    index = {r['trial']:r for r in rows}
    scheduled = {}
    for label,make in makers.items():
        for _,batch in field.plan(make(),rows):
            for item,slot in batch:
                key = item['config']
                if key in scheduled:
                    earlier,first = scheduled[key]
                    require(earlier==item and dict(slot,trial=first['trial'])==first,'Changed replicate')
                else:
                    scheduled[key] = item,slot
    for entry in scope:
        label,k = entry['scope'],entry['config']
        if label=='open':
            continue
        item,s = scheduled[k]
        for t in entry['trials']:
            old = index[t]
            require(old['config']==k and old['cohort'].startswith(label+'-') and
                    all(old[z]==s[z] for z in ('task','spec','initial','limits','verifier','feedback','origin')),
                    'Incompatible predecessor')
        yield label,item,dict(s,trial='repeat-'+label+'-'+k[:16])


def jobs(rows):
    from .atlas import DATA
    from research.phase_iv import suite,delivery
    ref = DATA/'deficits.jsonl'
    require(digest(ref)=='bbb84e555f6d89fd06f1b01ef146326625b5894b2ebdfcd3018298afaf3cea33','Changed enrollment')
    scope = list(read(ref))
    index = {r['trial']:r for r in rows}
    for entry in scope:
        if entry['scope']!='open':
            continue
        k = entry['config']
        prior = index[entry['trials'][0]]
        s, = (s for s in suite.index('scan-repair').values() if delivery.configuration(s,'target.sv')==k)
        require(all(prior[z]==s[z] for z in ('task','spec','initial','limits','verifier','feedback','origin')),
                'Scan repair drift')
        item = dict(file='target.sv',config=k,family=prior['family'],activity=prior['activity'],
                    runtime='direct',runner='episode',original=s['trial'])
        yield 'open',item,dict(s,trial='repeat-open-'+k[:16])
    yield from enrollment(rows,scope)


def batches(rows):
    portions = defaultdict(list)
    for name,i,s in jobs(rows):
        portions[name].append((i,s))
    for name in ('open','finite','activity','material','site'):
        items = sorted(portions[name],key=lambda z:z[0]['config'])
        size = 1 if name=='site' else 4
        for i in range(0,len(items),size):
            yield f'confirm-{name}-{i:02}',items[i:i+size]


def parents(rows,scope):
    history = {r['trial']:r for r in rows}
    # Preserve the historical ledger tie-break within the enrolled cohort.
    order = {key:i for i,key in enumerate(history)}
    prior = {}
    for cell in scope:
        anchors = [history[t] for t in cell['trials'] if history[t]['reviewed']]
        require(len(anchors)==cell['completed'] and all(
                r.get('study_role')!='reserved' and r['status'] not in ('paused','archived')
                and all(cell[k]==r[k] for k in ('config','provider','model','task','family'))
                for r in anchors),'Unqualified predecessor')
        require(len({r['activity'] for r in anchors})==1 and cell['config'] not in prior,
                'Ambiguous predecessor')
        prior[cell['config']] = max(anchors,key=lambda r:order[r['trial']])
    return prior


def collect(rows,index,pin,seen,versions,official=()):
    from . import interruptions,history,continuity
    from .atlas import DATA
    require(digest(index)==pin,'Unexpected supplemental manifest')
    groups = list(batches(rows))
    refs = list(read(index))
    added,totals = [],[]
    if refs and refs[0]['batch']==continuity.NAME:
        extra,cost = continuity.collect(index.parent,refs.pop(0),official,seen,versions)
        added.extend(extra)
        totals.append(cost)
    require((refs or added) and len(refs)<=len(groups),'Empty or excessive enrollment')
    # One configuration may appear under several historical activities. Use only
    # the actual two predecessors enrolled for this obligation, never an unrelated later alias.
    prior = parents(rows,read(DATA/'deficits.jsonl'))
    for (name,cells),ref in zip(groups[:len(refs)],refs,strict=True):
        require(name==ref['batch'],'Wrong continuation order')
        results,cost = interruptions.verify_batch(index.parent,ref,cells,seen)
        totals.append(cost)
        docs = read(index.parent/name/'records.jsonl')
        for r,doc in zip(results,docs,strict=True):
            t,method = r['trial'],name.split('-')[1]
            original = prior[r['config']]
            require(t not in versions and not r['public_gap'] and
                    all(r[k]==original[k] for k in ('initial','task','spec','origin','verifier','feedback','limits')),
                    'Supplemental trial differs')
            versions[t] = history.edits(doc)
            r.update({k:original.get(k) for k in ('domain','role','capability','base','activity',
                        'complexity','engineering_object')})
            r.update(phase='V',window=name,cohort=name,study_role='repeat',status='followup',
                     parent_trial=original['trial'],arm=doc['slot']['arm'],
                     component='repeat/'+r['family'],method=method,
                     industrial_evidence=[] if method=='open' else ['field runtime'])
            added.append(r)
    return added,totals
