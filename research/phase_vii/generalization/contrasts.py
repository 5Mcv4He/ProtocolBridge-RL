"""Within-seed, paired descriptive effects. Do not treat variants as independent."""
from collections import defaultdict
from research.phase_vi.assets import require
from . import bounds,returnrtl,driver,holdpins,wiring,aliases


def report(name,runs):
    from .review import paired_difference
    left,right,dataset,label,group={
        'bounds':('explicit','mixed',bounds.data,'role','group'),
        'driver':('copy','repair',lambda:driver.dataset()[0],'mode','group'),
        'returnrtl':('explicit','mixed',lambda:returnrtl.data()[0],'mode','group'),
        'wiring':('toggle','paired',lambda:wiring.dataset()[1],None,'object'),
        'holdpins':('toggle','paired',holdpins.data,None,'object'),
        'aliases':('direct','balanced',aliases.data,None,'object')
    }[name]
    tests=dataset()['test']
    jobs={r['run']:r['grade']['rows'] for r in runs}
    panels=defaultdict(list)
    for i,t in enumerate(tests):
        key=t[label] if label else 'fix' if t['start']!=t['desired'] else 'retain'
        if name=='aliases':
            key=t['id'].split('/')[0]+'/'+key
        panels[key].append(i)
    out=dict(control=left,intervention=right,seeds={})
    for seed in (712,942):
        def answers(arm):
            rows=jobs[f'{name}-{seed}-{arm}']
            require(all(t['id']==r['id'] for t,r in zip(tests,rows,strict=True)),'Unmatched pair')
            return [r['category']=='pass' if name=='driver' else r['passed'] for r in rows]
        a,b=map(answers,(left,right))
        bucket={}
        for panel,idx in panels.items():
            inputs=[dict(group=tests[i][group]) for i in idx]
            u=[a[i] for i in idx]
            v=[b[i] for i in idx]
            effect=paired_difference(inputs,u,v)
            require(sum(v)-sum(u)==effect['won']-effect['lost'],'Accounting error')
            bucket[panel]=dict(n=len(idx),control=sum(u),intervention=sum(v),**effect)
        out['seeds'][str(seed)]=bucket
    return out
