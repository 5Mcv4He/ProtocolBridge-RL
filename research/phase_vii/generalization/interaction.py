"""Recover the complete online public-observation boundary from the selected action."""
from random import Random
from ..archive import load
from research.phase_vi.assets import require


def scenarios(panel):
    seen={tuple(sorted(x['pair'])) for k in ('wave','transfer') for x in load(k)}
    rng=Random(1456)
    for i,p in enumerate(panel):
        if p['status']!='query':
            continue
        while True:
            a=rng.sample(range(256),2)
            key=tuple(sorted(a))
            if key not in seen:
                seen.add(key)
                break
        for mode,code in [('bits',('0','1')),('padded',('000','001')),('alias',tuple(f'{v:03}' for v in a))]:
            for swap in (0,1):
                for order in (0,1):
                    yield dict(idx=i,view=mode,code=code,swap=swap,order=order)


def action(p,setting):
    code=setting['code']
    def comparison(probe):
        a,b=[code[k] for k in probe['read'][::1-2*setting['swap']]]
        return a+' vs '+b
    pairs=[comparison(p[k]) for k in ['hit','miss'][::1-2*setting['order']]]
    return f'Which test separates the two RTLs? A: {pairs[0]} | B: {pairs[1]} Answer A or B.'


def measurement(p,setting,choice):
    # Only return the actual sample from the requested probe, including misses.
    key='hit' if choice==setting['order'] else 'miss'
    probe=p[key]
    code=setting['code']
    x,y=[code[k] for k in probe['read'][::1-2*setting['swap']]]
    sample=code[probe['sample']]
    return (f"Test {probe['edge']:04}. Predicted RTL output byte: A={x} B={y}. "
            f'Measured: {sample}. Which revision matches? Answer A or B.')


def summarize(series,panel,runs,logs):
    from collections import Counter
    grades={x['run']:{y['id']:y['passed'] for y in x['grade']['rows']} for x in runs}
    pairs=[[grades[f"{series}-{p['seed']}-{a}"][p['id']] for a in ('constant','joint')] for p in panel]
    require(len(pairs)==len(panel),'Incomplete pool')
    counts=Counter()
    strata={}
    for p,y in zip(panel,pairs):
        bucket=strata.setdefault(p['id'].split('/')[-1],Counter())
        bucket.update(n=1,left=y[0],right=y[1],reachable=any(y),queries=p['status']=='query')
        if p['status']!='query' and p['fallback'] is not None:
            bucket['fallback_pass']+=int(y[p['fallback']])
        counts[p['status']]+=1
        counts.update(left=y[0],right=y[1],reachable=any(y))
        if p['status']=='query':
            j=p['hit']['read'].index(p['hit']['sample'])
            counts.update(one_correct=sum(y)==1,oracle=y[j])
        elif p['fallback'] is not None:
            counts['fallback_pass']+=int(y[p['fallback']])
    modes={}
    sizes={}
    work=list(scenarios(panel))
    for run in logs:
        result=run['result']
        views={}
        for setting,row in zip(work,result['decisions'],strict=True):
            i=setting['idx']
            p=panel[i]
            mode=setting['view']
            tag=str(setting['swap'])+str(setting['order'])
            d=views.setdefault(mode,{}).setdefault(tag,Counter())
            q=int(row['probe'][0]<row['probe'][1])
            a=int(row['patch'][0]<row['patch'][1])
            require(row['request']==q and row['reply']==a,'Action mismatch')
            from research.phase_vi.assets import pin
            require(row['shown']==pin(action(p,setting)) and
                    row['feedback']==pin(measurement(p,setting,q)),'Feedback mismatch')
            if setting['view']=='alias':
                require(not row['seen'],'Contaminated primary transfer')
            useful=q==setting['order']
            choice=setting['swap']^a
            passed=useful and pairs[i][choice]
            d.update(n=1,informative=useful,match=useful and p['hit']['read'][choice]==p['hit']['sample'],
                     correct=passed,seen=row['seen'])
            condition=p['id'].split('/')[-1]
            d['correct_'+condition]+=int(passed)
            if useful:
                d['decidable']+=1
        modes[run['run']]=views
        sizes[run['run']]=result['unique']
    return dict(candidates=len(pairs),bounds=dict(counts),conditions=strata,by_policy=modes,unique=sizes)
