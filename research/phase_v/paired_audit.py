"""Check the experimental contrast against all public records, controls and sample receipts."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import digest,freeze,require
from . import snapshots,consume,policy_results,review_results,study_rules,interruptions,research

REVIEW = 'be953ce2b1e0a35ee8593a7254d1d4491c8d6daac3700031f493522f3c5bcd06'
ANSWERS = '09e984d4d8a882539a442223c3ef34603b868d63fc59993e5e5a6e7c04c58613'
UNCHANGED = 'ba9385ee2ce64355985968712991184f497d372c211d3d918b0c61f5ce55cf8d'
SAMPLE = '61ff7c723af3f33b445b0409922052cd5e41c8aeb76726f16b9221801eeff073'


def inspect(rows,starter,sample):
    by_trial = {r['trial']:r for r in rows}
    by_case = {r['problem']:r for r in starter}
    require(len(by_case)==len(starter)==12 and len(by_trial)==len(rows)==36,'Missing cases')
    require(Counter(x['panel'] for x in rows)=={k:3 for k in by_case},'Unpaired observations')
    for r in rows:
        require(r['compliant']==by_case[r['panel']]['final'],'Wrong initial outcome')
    expected = {t for t,r in by_trial.items() if 'drives' in r}
    for s in sample:
        name = s['control']
        require(name in expected,'Unenrolled delivery')
        expected.remove(name)
        r = by_trial[name]
        require(s['compile_exit']==s['run_exit']==0 and r['source']==s['delivery'],'Wrong receipt')
        study_rules.cf.verify(s,s)
    require(not expected,'Missing industrial check')
    return dict(measured=review_results.summarize(rows,3),
                unchanged=Counter(r['public'] for r in starter),
                tested_pass_but_failed=sum(r['public']=='PASS' and not r['final'] for r in starter),
                sample=dict(checks=len(sample),files=len({s['delivery'] for s in sample}),
                            passed=sum(s['status']=='pass' for s in sample),
                            seconds=sum(s['compile_seconds']+s['run_seconds'] for s in sample)))


def audit(prefix=None):
    snapshot = snapshots.PAIRED
    folder = snapshot.directory
    dev = snapshot.development.parent
    obs = list(consume.authenticated(folder/'review.jsonl',ANSWERS))
    controls = list(consume.authenticated(folder/'unchanged.jsonl',UNCHANGED))
    sample = list(consume.authenticated(folder/'review-vcs.jsonl',SAMPLE))
    result = inspect(obs,controls,sample)
    require(policy_results.report()==consume.single(consume.authenticated(folder/'comparison.jsonl',
            '8ff6eb69a4fa9cc7078235a57fe70d16fad15734916e28e042ca23e41c472a64')),'Policy metrics changed')
    if prefix:
        args = dev/'review-4.jsonl',REVIEW,3,prefix
        require(controls==list(review_results.baseline(prefix)),'Retention baseline mismatch')
        require(obs==list(review_results.evaluate(*args)),'Changed maintenance outcomes')
        for (info,_,_),row in zip(review_results.controls(*args),sample,strict=True):
            require(info.items()<=row.items(),'Observation disagreement')
        waves = study_rules.measured(dev,dev/'conflict-18.jsonl',study_rules.INDEX,3,prefix)
        require(list(waves)==list(consume.authenticated(folder/'observations.jsonl',policy_results.OBS)),
                'Changed policy outcomes')
    _,stats = snapshot.validate()
    older = snapshots.CLOSED.validate()[1]['overall']
    entries = list(consume.authenticated(snapshot.development, snapshot.validate()[0]['scope']['development']))
    require(entries[:-2]==list(snapshots.read(snapshots.CLOSED.development)),'Changed other studies')
    all_rows,seen = [],set()
    first = {}
    for bank,pin,index,answers in (
        (study_rules.RULES,study_rules.INDEX,'conflict-18.jsonl',
         [r for wave in snapshots.read(folder/'observations.jsonl') for r in wave['details']]),
        (review_results.m.REVIEW,REVIEW,'review-4.jsonl',obs)):
        expected = {t['trial']:t for t in answers}
        require(dict(bank=bank.stem,index=index,replications=3,sha256=pin) in entries[-2:],'Manifest drift')
        actions = Counter()
        for (key,pairs),ref in zip(research.blocks(bank,3),consume.authenticated(dev/index,pin),strict=True):
            require(ref['batch']==key,'Order drift')
            rows,_ = interruptions.verify_batch(dev,ref,pairs,seen)
            for row,d in zip(rows,snapshots.read(dev/key/'records.jsonl'),strict=True):
                t = expected.pop(row['trial'])
                require(all(row[k]==t[k] for k in ('requests','tokens','source','reward','repair','submitted')),
                        'Diagnostic binding failed')
                actions[next((e['action']['tool'] for e in d['trace'] if e['executed'] and
                              e['action']['tool']!='read'),'none')] += 1
            all_rows.extend(rows)
        require(not expected,'Incomplete wave')
        first[bank.stem] = actions
    totals = stats['overall']
    for k in ('tokens','requests','submitted','reviewed'):
        require(totals[k]-older[k]==sum(t[k] for t in all_rows),'Count drift')
    require(totals['launches']-older['launches']==len(all_rows)==228 and
            totals['success']-older['success']==sum(r['reward']==1 for r in all_rows) and
            len(seen)==sum(t['requests'] for t in all_rows),'Outcome drift')
    return dict(root=snapshot.current,first_non_read=first,maintenance=result)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,help='Also execute fresh HDL rechecks')
    opt = parser.parse_args()
    print(freeze(opt.out,[audit(opt.prefix)]))
