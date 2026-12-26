"""Supplemental receipt checks. No local models or private logs needed."""
from collections import Counter
from . import industrial,filtering,whole
from research.phase_vi.assets import require
from ..archive import load


def vcs(runs,changes,receipts,dual,simulate):
    if simulate:
        rebuilt=[e[0] for e in industrial.sample(runs,changes,dual)]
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


def modules(runs,checks,validate):
    from .review import model
    train,data,_=whole.data()
    if validate:
        require(checks==whole.admission(),'Training control changed')
    output={}
    for run in runs:
        x=model(run,{'whole-train.json':train,'whole-test.json':data},'module_fit')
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
