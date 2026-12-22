"""Disentangle hypothesis selection, behavior grouping and efficient retest construction."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from research.phase_iv6.coverage import freeze, read, require
from . import consume, production_results as study, production_support as support
from .production_results import review

ROOT = study.DATA/'support'
PIN = '9aa18af6f4c16c049b5122761d1f2a86a00813d50074b4bfd3b74367654f410f'


def classify(groups,expected):
    names = {s for group in groups for s in group}
    target = {s for group in expected for s in group}
    if names-target:
        return 'extra_and_missing' if target-names else 'extra'
    if target-names:
        return 'missing'
    if {frozenset(g) for g in groups}!={frozenset(g) for g in expected}:
        return 'partition'
    return 'order' if groups!=expected else 'correct'


def measure(job,submission,reward):
    """Treat malformed or unsubmitted answers as unknown at every diagnostic level."""
    if reward is None:
        return dict(membership='unscored',program='unscored')
    _,pairs,classes,minimum = review.obligations(job)
    groups,ops = job.parse(submission.encode())
    membership = classify(groups,classes)
    # Compare program alone against the set of faults implied by the measurement.
    _,outputs = review.walk(job.model,job.diagnosis[0],ops)
    separates = all(outputs[i]!=outputs[j] for i,j in pairs)
    require(not separates or len(ops)>=minimum,'Minimum length invalidated')
    program = ('separates' if separates else 'misses')+('_long' if len(ops)>minimum else '_in_budget')
    require(reward==int(membership=='correct' and program=='separates_in_budget'),
            'Wrong joint verdict')
    return dict(membership=membership,program=program)


def examine(folder,pins,module):
    entries = module.index()
    for j,d in study.documents(folder,entries,pins,module):
        p = entries[j['config']][3]
        if not isinstance(p,support.Log):
            continue
        mode = 'cold' if p.restart else 'warm'
        reward = d['audit']['reward']
        base = dict(trial=j['trial'],wave=j['wave'],mode=mode,arm=getattr(p,'aid','unaided'),
                    history=study.semantics.key(p.family,p.prefix,p.observed),
                    family=p.family,reward=reward,minimum=review.obligations(p)[-1])
        yield dict(base,**measure(p,d.get('submission'),reward))


def tally(rows):
    return dict(n=len(rows),correct=sum(r['reward']==1 for r in rows),
                failed=sum(r['reward']==0 for r in rows),
                null=sum(r['reward'] is None for r in rows),
                membership=Counter(r['membership'] for r in rows),
                program=Counter(r['program'] for r in rows),
                joint=Counter(r['membership']+'/'+r['program'] for r in rows))


def effect(rows):
    results = Counter()
    for r in rows:
        results[r['arm']] += int(r['reward']==1)
    n = sum(r['arm']=='groups' for r in rows)
    require(n>0 and n==sum(r['arm']=='table' for r in rows)==len(rows)//2,
            'Missing treatment')
    return (results['groups']-results['table'])/n


def compare(data):
    history = sorted({r['history'] for r in data})
    contrasts = [effect([r for r in data if r['history']!=k]) for k in history]
    return dict(histories=len(history),groups_minus_table=effect(data),
                leave_one_history=[min(contrasts),max(contrasts)],
                by_history={k:effect([r for r in data if r['history']==k]) for k in history})


def build(pins,out,prefix,simulate=False):
    old = study.manifest()
    require(pins['base']==study.PIN,'Unknown base release')
    seen = study.verify_prior()
    baseline,stats = study.results(study.DATA,old,out/'base',prefix,simulate,seen)
    require(freeze(out/'base/results.jsonl',[stats])==old['results'],'Changed base totals')
    before = list(examine(study.DATA,old,study.wave))
    rows,meters = study.audit(ROOT,pins,prefix,simulate,seen,support)
    after = list(examine(ROOT,pins,support))
    eligible = {r['history'] for r in before if r['minimum']}
    require(len(eligible)==13 and {r['history'] for r in after}==eligible and
            len(before)==90 and len(after)==len(rows)==156,'Support population drift')
    contrasts = list(study.pairs(rows))
    require(len(contrasts)==78,'Missing contrast')
    by_trial = {r['trial']:r for r in after}
    for r in rows:
        x = by_trial[r['trial']]
        require(r['reward']==x['reward'] and r['wave']==x['wave'] and r['arm']==x['arm'],
                'Retest linkage failure')
    summary = dict(unaided=tally(before),
                   unaided_nonempty=tally([r for r in before if r['minimum']]),
                   aided=study.summary(rows),cost=study.cost(rows,meters),
                   combined=study.summary(baseline+rows),
                   contrasts=Counter(c['outcome'] for c in contrasts),
                   sensitivity=compare(after),
                   diagnostics=freeze(out/'diagnostics.jsonl',before+after),
                   pairs=freeze(out/'pairs.jsonl',contrasts),
                   meters=freeze(out/'meters.jsonl',meters))
    for label in ('arm','mode','family'):
        summary[label] = {k:tally([r for r in after if r[label]==k]) for k in sorted(
            {r[label] for r in after})}
    summary['interaction'] = {a+'/'+mode:tally(
        [r for r in after if r['arm']==a and r['mode']==mode])
        for a in summary['arm'] for mode in summary['mode']}
    return baseline+rows,summary


def manifest():
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    require(pins['base']==study.PIN and pins['plan']==study.SUPPORT_PLAN,'Changed enrollment')
    return pins


def table(name):
    require(name in ('summary','diagnostics','pairs','integration'),'Unknown result')
    return consume.authenticated(ROOT/(name+'.jsonl'),manifest()[name])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation',required=True)
    sub.add_parser('summary')
    sub.add_parser('trace').add_argument('trial')
    command = sub.add_parser('build')
    command.add_argument('out',type=Path)
    command.add_argument('prefix',type=Path)
    command.add_argument('--simulate',action='store_true')
    command.add_argument('--join',type=Path,nargs=7,
                         metavar=('ROOT','CLOCK','SAMPLES','CODEC','HISTORY','INCREMENT','PRIOR'))
    args = parser.parse_args()
    pins = manifest()
    if args.operation=='summary':
        print(json.dumps(dict(consume.single(table('summary')),
                              census=consume.single(table('integration'))['census']),indent=2))
    elif args.operation=='trace':
        print(json.dumps(consume.single(d for j,d in study.documents(ROOT,support.index(),pins,support)
                                       if j['trial']==args.trial)))
    else:
        args.out.mkdir(parents=True,exist_ok=False)
        rows,stats = build(pins,args.out,args.prefix,args.simulate)
        require(freeze(args.out/'summary.jsonl',[stats])==pins['summary'] and
                all(stats[k]==pins[k] for k in ('pairs','diagnostics')),'Changed study')
        if args.simulate:
            info = study.industrial(study.DATA,study.manifest(),args.prefix)
            require(freeze(args.out/'industry.jsonl',[info])==study.manifest()['industry'],
                    'Changed industrial evidence')
        if args.join:
            root,clock,samples,codec,history,increment,prior = args.join
            report = study.integrate(rows,root,clock,samples,args.out,codec,history,increment,prior)
            require(freeze(args.out/'integration.jsonl',[report])==pins['integration'],'Changed lineage')
