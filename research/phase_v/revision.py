"""Review historical media awards at the original observation boundary plus directed conflicts."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6 import stability
from research.phase_iv6.coverage import digest,freeze,read,require
from . import benchmark,cancellation,consume,product,raster,suite

VERSION = 'capture-priority-v2'
GATE = '6e156852ff758241eb66794dc54e46d4a1f9656f1400abefe3544bb476ac885c'
OBJECTS = {p.name for p in raster.MEDIA.engine.design.objects()}


def expected(r,objects=OBJECTS):
    return r['phase']=='V' and r['task'] in objects and r['submitted'] and r['category'] in (
        'pass','transition_mismatch')


def gate():
    path = suite.ROOT/'capture-controls.jsonl'
    require(digest(path)==GATE,'Changed media controls')
    actions = Counter((r['task'],r['control'],r['status']) for r in read(path))
    require(actions=={(t,k,'counterexample' if k=='priority' else 'pass'):1 for t in OBJECTS
                      for k in ('forward','reverse','priority')},'Incomplete controls')


def apply(row,src,verdict,prefix):
    if row['task'] not in OBJECTS:
        from . import withdrawal
        return withdrawal.apply(row,src,verdict,prefix)
    gate()
    new = dict(verdict,original_reward=verdict['reward'],method=VERSION)
    if verdict['reward']==1:
        p,m = next((p,m) for p,m in raster.jobs() if p.name==row['task'])
        checked = cancellation.run(raster.MEDIA,p,m,src.read_bytes().decode(),prefix)
        require(checked['source']==digest(src)==verdict['source'],'Different graded delivery')
        if checked['status']=='counterexample':
            new.update(reward=0,category='capture_priority_mismatch')
    return new


def rerate(r,check):
    require(r['trial']==check['trial'] and r['task']==check['task'] and
            r['source']==check['source'] and r['reward']==check['reward'] and
            check['status'] in ('pass','counterexample'),'Misbound review')
    if check['status']=='pass' or r['reward']!=1:
        return r
    label = 'capture_priority_mismatch' if r['task'] in OBJECTS else 'frame_withdrawal_mismatch'
    return dict(r,reward=0,category=label,candidate=False,repair=False)


def build(root,pin,prefix,out,frames=False):
    gate()
    summary = consume.single(consume.authenticated(root/'summary.jsonl',pin))
    rows = list(consume.rows(root,pin))
    checks = list(raster.audit((r for r in rows if r['phase']=='V'),suite.ROOT,prefix))
    targets = OBJECTS
    version = VERSION
    if frames:
        from . import withdrawal
        withdrawal.gate()
        version = withdrawal.VERSION
        targets = OBJECTS | withdrawal.OBJECTS.keys()
        checks.extend(withdrawal.audit((r for r in rows if r['phase']=='V'),suite.ROOT,prefix))
    index = {x['trial']:x for x in checks}
    require(len(checks)==len(index) and index.keys()=={r['trial'] for r in rows if expected(r,targets)},
            'Coverage mismatch')
    linked = [r for r in rows if r['phase']=='V' and r['task'] in targets and r['reward']==1]
    require(all(r['trial'] in index for r in linked),'Missing positive')
    revised,views,rejected = [],[],[]
    for r in rows:
        view = r.pop('eligibility')
        check = index.get(r['trial'])
        v = rerate(r,check) if check else r
        if check and r['reward']!=v['reward']:
            rejected.append(r['trial'])
            view = dict(view,positive_for_review=False,outside_reserve=False,outside_panels=False,
                        exclusions=view['exclusions']+[v['category']])
        views.append(view)
        if r['phase']=='V':
            r.update(current_reward=v['reward'],current_category=v['category'],current_repair=v['repair'])
            if check:
                r['priority_check'] = check['status']
            revised.append(v)
    out.mkdir(exist_ok=False)
    formal = [r for r in revised if r['study_role']=='standard']
    updated = dict(summary,revision=version,previous=pin,
                   all_views=product.usage(views),new_views=product.usage([x for x in views if x['phase']=='V']),
                   conflicts=rejected,accepted_before=len(linked),current=stability.rates(revised))
    files = dict(ledger=rows,eligibility=views,checks=checks,
                 requirements=consume.authenticated(root/'requirements.jsonl',summary['files']['requirements']))
    if formal:
        files['scores'] = consume.authenticated(root/'scores.jsonl',summary['files']['scores'])
        files['current_scores'] = [benchmark.report(formal)]
    updated['files'] = {k:freeze(out/(k+'.jsonl'),data) for k,data in files.items()}
    return freeze(out/'summary.jsonl',[updated])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--frames',action='store_true',help='Include decoded frame withdrawal checks (v3)')
    a = parser.parse_args()
    print(build(a.root,a.sha256,a.prefix,a.out,a.frames))
