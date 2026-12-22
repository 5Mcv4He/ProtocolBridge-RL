"""Matched denominators for policy changes. Keep missing answers in the primary endpoint."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import freeze,require
from . import consume,release,study_rules as study

FOLDER = release.DATA/'paired'
OBS = 'ee8e7e9cf24a93c6fee8c112a69e3765ce87511c4d5a7dbe4596a084dfbd9ff5'
VCS = '15327f0594dbccb1392c4db9b4a7f0f1c9a0516979e5b648746a6ed3ecac71e7'


def audit_sample(waves):
    actual = list(consume.authenticated(FOLDER/'sample-vcs.jsonl',VCS))
    for (expected,_,_),result in zip(study.selection(release.DATA/'development',waves),actual,strict=True):
        require(expected.items()<=result.items() and result['compile_exit']==result['run_exit']==0,
                'Wrong industrial sample')
        study.cf.verify(expected,result)
    return dict(checks=len(actual),files=len({x['delivery'] for x in actual}),
                passed=sum(x['status']=='pass' for x in actual),
                seconds=sum(x['compile_seconds']+x['run_seconds'] for x in actual))


def contrast(rows):
    return dict(pairs=len(rows),both=sum(r['both'] for r in rows),
                neither=sum(not r['first'] and not r['second'] for r in rows),
                comparable=sum(r['same'] is not None for r in rows),
                same_function=sum(r['same'] is True for r in rows),
                exact_response=sum(r.get('exact_response',False) for r in rows),
                changed_elsewhere=sum(bool(r.get('outside')) for r in rows))


def summary(waves):
    pairs = []
    data = []
    specific = []
    policies = list(study.panel.design.cells())
    arms = study.panel.design.ARMS
    for wave in waves:
        details = {(t['contract'],t['arm']):t for t in wave['details']}
        require(len(details)==len(wave['details'])==len(policies)*len(arms),'Incomplete wave')
        data.extend(details.values())
        pairs.extend(wave['pairs'])
        for p in policies:
            if p.policy:
                continue
            q = study.panel.design.Cell(p.family,True)
            for arm in arms:
                a,b = details[p.name,arm],details[q.name,arm]
                ok = a['reward']==b['reward']==1
                if arm in study.panel.SHARED:
                    require(p.source(arm)==q.source(arm),'Different public starts')
                    record = consume.single(x for x in wave['pairs'] if x['kind']=='same_start'
                                            and x['contract']==p.name and x['left']==arm)
                    require(record['both']==ok,'Score mismatch')
                specific.append(dict(family=p.family,arm=arm,both=ok,replicate=wave['replicate']))
    def by_arm(arm):
        rows = [r for r in data if r['arm']==arm]
        matches = [r for r in specific if r['arm']==arm]
        return dict(starts=len(rows),pairs=len(matches),both=sum(r['both'] for r in matches),
                    passed=sum(r['reward']==1 for r in rows),missing=sum(r['reward'] is None for r in rows),
                    retained_metrics=sum('before' in r for r in rows),
                    regression=sum(r.get('regressed',0)>0 for r in rows),
                    fixes_and_breaks=sum(r.get('fixed',0)>0 and r['regressed']>0 for r in rows))
    def matched(*names):
        block = [r for r in specific if r['arm'] in names]
        return dict(pairs=len(block),both=sum(r['both'] for r in block),
                    by_object=Counter(r['family'] for r in block if r['both']))
    return dict(replicates=[r['replicate'] for r in waves],responses=Counter(r['category'] for r in data),
                arms={arm:by_arm(arm) for arm in arms},
                guided=matched('polarity','priority'),without_priority=matched('polarity'),
                common=matched('shared','rewrite','coupled'),
                equivalent=contrast([r for r in pairs if r['kind']=='equivalent_fault']),
                shared=contrast([r for r in pairs if r['kind']=='same_start']),
                consistent_problems=sum(n==len(waves) for n in
                    Counter(r['problem'] for r in data if r['reward']==1).values()),
                consistent_pairs=sum(n==len(waves) for n in
                    Counter((r['family'],r['arm']) for r in specific
                            if r['arm'] in study.panel.SHARED and r['both']).values()))


def report():
    waves = list(consume.authenticated(FOLDER/'observations.jsonl',OBS))
    require([w['replicate'] for w in waves]==[1,2,3] and all(w['manifest']==study.INDEX for w in waves),
            'Unexpected study scope')
    return dict(open=OBS,industrial=VCS,sample=audit_sample(waves),exploration=summary(waves[:1]),
                confirmation=summary(waves[1:]),combined=summary(waves))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    print(freeze(cli.parse_args().out,[report()]))
