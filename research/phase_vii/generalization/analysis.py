"""Supplemental receipt checks. No local models or private logs needed."""
from collections import Counter
from . import industrial,filtering,whole
from research.phase_vi.assets import require
from ..archive import load


def vcs(runs,changes,receipts,dual,simulate,external=False):
    if simulate:
        rebuilt=[e[0] for e in industrial.sample(runs,changes,dual,external)]
        require(rebuilt==[{k:r[k] for k in meta} for meta,r in zip(rebuilt,receipts,strict=True)],
                'Reconstructed industrial sample differs')
    items={(x['run'],x['id']):x for x in changes['records']}
    require(len(set(r['source'] for r in receipts))==len(receipts),'Duplicate VCS sample')
    for row in receipts:
        change=items[row['run'],row['id']]
        require(row['open']==change['current'] and row['errors']==change['after'] and
            (row['label']=='success')==(row['errors']==0),'Wrong waveform')
    return dict(n=len(receipts),matched=sum(r['industrial']==r['open'] for r in receipts),
          objects=len(set(r['object'] for r in receipts)),strata=dict(Counter(r['label'] for r in receipts)),
          build=sum(x['build_s'] for x in receipts),simulation=sum(x['simulation_s'] for x in receipts))


def filtered(runs,tree_runs,controls):
    from .review import model,check_scores
    tasks=filtering.inputs(controls['trees'])
    known={r['run']:r['result'] for r in tree_runs}
    known.update({r['run']:r for r in load('learning')})
    results={}
    for r in runs:
        cfg=r['result']['config']
        x=model(r,{'filtered.json':tasks},'reread' if 'parent' in cfg else 'decision')
        if 'parent' in cfg:
            require(cfg['adapter']==known[cfg['parent']]['adapter'],'Wrong policy')
        for k,v in tasks['test'].items():
            check_scores(v,x['scores'][k])
        results[r['run']]=filtering.evaluate(controls['trees'],controls['checks'],tasks['test'],x['scores'])
    require(len(results)==len(runs)==5,'Missing policy')
    return results


def modules(runs,checks,validate,parents=None):
    from .review import model
    train,data,_=whole.data()
    if validate:
        require(checks==whole.admission(),'Training control changed')
    output={}
    inputs={'whole-train.json':train,'whole-test.json':data}
    if parents:
        from . import language
        inputs={'language-fit.json':language.data()[0],'whole-test.json':data}
        require({r['run'] for r in runs}=={'back-712-prose','back-942-prose'},'Unknown retention panel')
    for run in runs:
        x=model(run,inputs,'module_fit')
        if parents:
            parent,=[p['result'] for p in parents if p['run']==run['run'].replace('back-','lang-')]
            cfg=x['plan']
            require(x['steps']==0 and x['weights']==parent['weights'] and cfg['adapter']==parent['adapter']
                    and cfg['short_tokens']==448 and cfg['max_tokens']==1280,'Retention drift')
        if validate:
            require(whole.grade(x['rows'])==run['grade'],'Full module score changed')
        ledger={}
        for t,g,y in zip(data['test'],run['grade']['rows'],x['rows'],strict=True):
            require(t['id']==g['id']==y['id'],'Grade binding')
            ledger.setdefault(t['group'],[]).append((t,g,y))
        summary={}
        for group,rows in ledger.items():
            by=Counter()
            for t,g,y in rows:
                by[t['object']]+=int(g['passed'])
            summary[group]=dict(n=len(rows),success=sum(by.values()),by_object=dict(by),
                 categories=dict(Counter(g['category'] for t,g,y in rows)),
                 tokens=sum(y['tokens'] for t,g,y in rows),stops=dict(Counter(y['stop'] for t,g,y in rows)))
            if group!='system':
                summary[group].update(robust=sum(z==4 for z in by.values()),
                     first=sum(g['passed'] and t['priority']==t['order'] for t,g,y in rows),
                     second=sum(g['passed'] and t['priority']!=t['order'] for t,g,y in rows))
        output[run['run']]=summary
    require(len(output)==len(runs),'Repeated fit')
    return output


def windows(runs,controls,previous,validate):
    from . import gating
    from .review import model,paired_difference,arms
    data=controls['mine']
    train=gating.train(data['parents'])
    test=gating.exercise(validate)
    if validate:
        require(test['controls']==controls['initial'] and
                gating.validate_labels(data['parents'])==controls['micro'],'Gate control drift')
    test['controls']=controls['initial']
    prior={r['source'] for run in previous for r in run['grade']['single'] if 'source' in r}
    overlap={r['object']+'/'+r['defect'] for r in test['test'] if r['init'] in prior}
    require(overlap=={'finite_ahb_apb_v1/unguarded'},'Unidentified development sample')
    require({r['run'] for r in runs}==arms('mask',['invert','exposure']),'Missing gate fit')
    counts={}
    for run in runs:
        x=model(run,{'window-train.json':train,'window-test.json':test},'sft')
        if validate:
            require(gating.grade(x['rows'])==run['grade'],'Gate score drift')
        by={}
        for t,r in zip(test['test'],run['grade']['rows'],strict=True):
            require(t['id']==r['id'],'Mismatched grade')
            by.setdefault(t['mode']+'/'+t['defect'],{})[t['object']]=r['passed']
        counts[run['run']]={k:dict(n=len(v),success=sum(v.values()),by_object=v) for k,v in by.items()}
    diff={}
    for seed in [712,942]:
        for role in by:
            rows=[t for t in test['test'] if t['mode']+'/'+t['defect']==role]
            a,b=[[counts[f'mask-{seed}-{arm}'][role]['by_object'][t['object']] for t in rows]
                 for arm in ('invert','exposure')]
            diff[str(seed)+'/'+role]=paired_difference(rows,a,b)
    return dict(counts=counts,contrasts=diff,development=sorted(overlap))


def external(runs,controls,prior,validate):
    from . import replication,paired
    from .review import model,paired_difference,arms
    panel=replication.build(validate)
    if validate:
        require(panel['controls']==controls,'External controls changed')
    panel['controls']=controls
    train=paired.joint()
    seen={row['prompt'] for arm in train.values() for row in arm}
    require(all(r['prompt'] not in seen for r in panel['test']),'Repeat input')
    expected=arms('other',['constant','joint'])
    require(len(runs)==5 and {r['run'] for r in runs}==expected,'Unexpected replication jobs')
    known={r['run']:r['result'] for r in prior}
    results={}
    comparison={}
    byarm={}
    for r in runs:
        name=r['run']
        x=model(r,{'joint.json':train,'external2.json':panel},'sft')
        parent=known[name.replace('other-','twin-')]
        require(x['weights']==parent['weights'] and x['plan'].get('adapter')==parent.get('adapter')
            and x['steps']==0,'Unexpected adaptation')
        if validate:
            require(replication.grade(x['rows'])==r['grade'],'External grade drift')
        out={}
        bymode={}
        for t,y in zip(panel['test'],r['grade']['rows'],strict=True):
            require(t['id']==y['id'],'Wrong response')
            bymode.setdefault(t['mode'],[]).append(y['passed'])
        examples=[r for r in panel['test'] if r['mode']=='system']
        for mode,hits in bymode.items():
            by=Counter()
            for t,ok in zip(examples,hits,strict=True):
                by[t['object']]+=int(ok)
            out[mode]=dict(n=len(hits),success=sum(hits),by_object=dict(by),robust=sum(v==4 for v in by.values()))
        results[name]=out
        byarm[name]=bymode
        for mode in ('system','terms','distant'):
            comparison[name+'/'+mode]=paired_difference(examples,bymode[mode],bymode['guided'])
    for seed in [712,942]:
        for key in bymode:
            comparison[str(seed)+'/'+key]=paired_difference(examples,
                byarm[f'other-{seed}-constant'][key],byarm[f'other-{seed}-joint'][key])
    return dict(by_run=results,contrasts=comparison)


def proof(runs,cuts,live,simulate):
    from .combinational import audit
    import os
    if simulate and os.environ.get('YS'):
        for active,record in ((False,cuts),(True,live)):
            require(audit(runs,active)['records']==record['records'],'Proof changed')
    for a,b in zip(cuts['records'],live['records'],strict=True):
        require(a['miter']==b['miter'] and a['predictions']==b['predictions'],'Cut changed')
    ref={(r['run'],y['id']) for r in runs for y in r['grade']['rows']
         if y['category'] in ('pass','opposite','other')}
    all_keys=[tuple(k) for row in cuts['records'] for k in row['predictions']]
    require(set(all_keys)==ref and len(ref)==len(all_keys),'Unmatched proof')
    return {mode:dict(distinct=len(result['records']),outputs=len(all_keys),
             disagreement=sum(len(r['predictions']) for r in result['records'] if r['passed']!=r['equivalent']),
             equivalent=sum(r['equivalent'] for r in result['records']),
             differing_cuts=sum(r['passed']!=r['equivalent'] for r in result['records']))
             for mode,result in [('unconditional',cuts),('active',live)]}


def fences(runs,records,validate):
    """Only unwrap an entire closed code block. Never patch a truncated completion."""
    from .rendering import sensitivity,remove_fence
    from research.phase_vi.assets import pin
    output={}
    for run,record in zip(runs,records,strict=True):
        body=run['result']
        require(run['run']==record['run'],'Different response set')
        if validate:
            require(sensitivity(body)==record['rows'],'Presentation analysis changed')
        n=0
        for raw,v in zip(body['rows'],record['rows'],strict=True):
            src=remove_fence(raw['text'])
            require(raw['id']==v['id'] and v['sha']==pin(src.strip())
                    and v['wrapped']==(src!=raw['text']),'Altered contents')
            n+=int(v['wrapped'])
        output[run['run']]=dict(wrapped=n,passed=sum(x['passed'] for x in record['rows']),
                      rescued=sum(a['passed'] and not b['passed'] for a,b in
                                  zip(record['rows'],run['grade']['rows'],strict=True)))
    return output
