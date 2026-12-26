"""One offline, receipt-driven review. Optional local EDA regrade on the frozen cut."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from .uptake import uptake
from .diagnosis import diagnose, preference_counts

from research.phase_vi.assets import require
from .archive import load, ROOT
from .assessment import review
from .effects import evaluate
from .shortcut import audit as shortcut
from .historical import atlas
from .rubric import audit


def balance():
    sessions = {x['slot']['trial']:x for x in load('agents')}
    fees = Counter()
    for b in load('batches'):
        requests = tokens = cold = 0
        for trial,seal in b['trials'].items():
            d = sessions.pop(trial)
            require(d['seal']==seal, 'Receipt does not match batch')
            requests += len(d['calls'])
            for call in d['calls']:
                z = call['response']['usage']
                tokens += z['total_tokens']
                cold += 2*z['prompt_tokens']+8*z['completion_tokens']
        require((requests,tokens,cold)==(b['requests'],b['usage']['tokens'],
                b['usage']['undiscounted_micro_cny']), 'Payment meter mismatch')
        fees.update(b['usage'])
        fees['batches'] += 1
        fees['wall_seconds'] += b['ended']-b['started']
    require(not sessions,'Missing batch')
    return fees


def engineering():
    scan = {x['key']:x for x in load('serial')}
    vcs = list(load('scan-vcs'))
    counts = Counter()
    for r in vcs:
        parent = scan[r['trial']]
        require(r['sha']==parent['sha'] and r['fresh']==r['industrial'] and r['status']=='resolved'
                and parent['reward']==r['expected'],'Invalid industry check')
        counts['scan_pass' if r['expected'] else 'scan_fail'] += 1
        counts['scan_missed'] += int(r['missed'])
    for r in [*vcs,*load('vcs')]:
        counts[r['status']] += 1
        counts['compile_s'] += r['build_s']
        counts['sim_s'] += r.get('sim_s',0)
    for r in load('formal'):
        counts['formal_'+r['proof']] += 1
        for name,info in r['tools'].items():
            counts[name+'_s'] += info['seconds']
    return counts


def recompute(grade=False):
    result = dict(history=atlas()[1], agents=review(grade)[0], meters=balance(),
                  diagnosis=diagnose(), preferences=preference_counts(),
                  rubric=audit(), placement=uptake(), industrial=engineering(), shortcut=shortcut(), learning=evaluate())
    require(result['agents']['all']['tokens']==result['meters']['tokens'],'Inconsistent meter')
    return result


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('--rescore',action='store_true')
    p.add_argument('--save',type=Path)
    args = p.parse_args()
    report = recompute(args.rescore)
    if args.save:
        with args.save.open('x') as f:
            json.dump(report,f,indent=2,sort_keys=True)
            print(file=f)
    else:
        expected = json.loads((ROOT/'results.json').read_text())
        require(report==expected,'Changed analysis')
        print('Verified', report['history']['records'], report['agents']['all']['n'],
              report['learning']['single']['usage']['requests'],len(report['learning']['local']))
