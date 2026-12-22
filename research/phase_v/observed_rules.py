"""Retrospective, round-aligned contrasts on shared design and scaffold starts."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import freeze,require,read
from . import catalog,consume,release,rule_pairs as rp


def index(root):
    rows = {}
    for r in consume.rows(root,release.CURRENT,phase='V'):
        if r['study_role'] not in ('calibration','development') or r['component'] not in catalog.CLOCKED:
            continue
        tag = r['trial'].split('-')[-2]
        if tag=='round4':
            continue
        require(tag in ('pilot','round1','round2','round3','cal1','cal2','cal3'),'Unknown period')
        period = 1 if tag=='pilot' else int(tag[-1])
        key = r['task'],r['origin'],period
        require(key not in rows and r['model']=='deepseek-flash','Duplicated or mixed exposure')
        rows[key] = r
    require(len(rows)==1860,'Unexpected retrospective denominator')
    return rows


def probe(bank,p,m,r,prefix):
    if not r['submitted'] or r['category'] not in ('transition_mismatch','pass'):
        return None
    folder = release.DATA/r['study_role']/r['window']
    doc = consume.single(x for x in read(folder/'records.jsonl') if x['slot']['trial']==r['trial'])
    text = doc['submission']
    require(rp.fingerprint(text)==r['source'] and doc['audit']['reward']==r['reward'],'Submission drift')
    rec = rp.sim.run(bank,p,m,text,prefix)
    return rec['status']=='pass'


def observe(root,prefix):
    rows = index(root)
    manifest = consume.authenticated(release.DATA/'results/rule-pairs.jsonl',rp.PIN)
    for (bank,p,q),info in zip(rp.pairs(),manifest,strict=True):
        require(info['tasks']==[p.name,q.name],'Contract mismatch')
        mats = rp.surfaces(bank,p,q)
        require(info['vectors']==[rp.fingerprint(m[1]) for m in mats],'Stimulus drift')
        for origin in bank.engine.design.STARTS:
            if p.source(origin)!=q.source(origin):
                continue
            require(origin in ('design','scaffold'),'Unexpected common error')
            for period in (1,2,3):
                pair = [rows[d.name,origin,period] for d in (p,q)]
                for k in ('provider','model','feedback','limits','runtime','initial','verifier','file'):
                    require(pair[0][k]==pair[1][k],'Unmatched '+k)
                for r,d in zip(pair,(p,q),strict=True):
                    require(rp.fingerprint(d.source(origin))==r['initial'] and
                            rp.fingerprint(d.spec())==r['spec'],'Historical start mismatch')
                own = [probe(bank,d,m,r,prefix) for d,m,r in zip((p,q),mats,pair,strict=True)]
                revised = [r['current_reward'] for r in pair]
                yield dict(bank=bank.stem,family=p.family,observer=p.observer,origin=origin,round=period,
                           tasks=info['tasks'],trials=[r['trial'] for r in pair],
                           initial=pair[0]['initial'],rewards=revised,contrast=own,
                           same_submission=(pair[0]['source']==pair[1]['source']
                                            if all(r['submitted'] for r in pair) else None),
                           both=revised==[1,1],both_checked=revised==[1,1] and own==[True,True])


def table(rows):
    names = {r['tasks'][0] for r in rows if r['origin']=='scaffold'}
    for arm in ('design','scaffold'):
        for shared_only in ((False,True) if arm=='design' else (True,)):
            selected = [r for r in rows if r['origin']==arm and (not shared_only or r['tasks'][0] in names)]
            scores = [x for r in selected for x in r['rewards']]
            successes = Counter(r['tasks'][0] for r in selected if r['both_checked'])
            yield dict(start=arm,common=shared_only,pairs=len(selected),correct=scores.count(1),
                       null=scores.count(None),both=sum(r['both'] for r in selected),
                       both_checked=sum(successes.values()),all_rounds=sum(n==3 for n in successes.values()),
                       changed=sum(y==1 and ok is not True for r in selected
                                   for y,ok in zip(r['rewards'],r['contrast'],strict=True)),
                       same=sum(r['same_submission'] is True for r in selected))


def matched(rows):
    """Keep only contrasts where both rules also shared exactly the same scaffold."""
    groups = {}
    for row in rows:
        key = tuple(row['tasks']),row['round']
        arms = groups.setdefault(key,{})
        require(row['origin'] not in arms,'Repeated round')
        arms[row['origin']] = row
    counts = Counter()
    for arms in groups.values():
        require('design' in arms,'Missing design')
        if 'scaffold' not in arms:
            continue
        a,b = arms['design'],arms['scaffold']
        require(a['family']==b['family'] and a['observer']==b['observer'],'Unmatched role')
        counts[a['family'],a['observer'],a['both_checked'],b['both_checked']] += 1

    def contrast(skip=None):
        cells = Counter()
        for (family,_,a,b),n in counts.items():
            if family!=skip:
                cells[a,b] += n
        return dict(pairs=sum(cells.values()),both=cells[True,True],
                    design_only=cells[True,False],scaffold_only=cells[False,True],
                    neither=cells[False,False])

    full = contrast()
    leave_one = {}
    for name in sorted({key[0] for key in counts}):
        sub = contrast(name)
        if sub['pairs']:
            leave_one[name] = (sub['scaffold_only']-sub['design_only'])/sub['pairs']
    return dict(full,leave_one_family_out=leave_one)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    rows = list(observe(args.root,args.prefix))
    print(list(table(rows)))
    print(matched(rows))
    print(freeze(args.out,rows))
