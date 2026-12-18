"""Bind independent observations to original submissions without modifying a reward."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .audit import fingerprint, require
from .challenge import cases
from .bounded import BANK, FIFO, QUEUE, REGISTER
from .report import ck, load

ROOT = Path('experiments/phase-ii')
DOMAINS = {'finite-uart-task-v1': ('reset','timing','data'),
           'register-checker-v1': ('reset','state','identity'),
           'apb-register-contract-v1': ('state', 'reset', 'timing', 'response', 'readback'),
           'fifo-checker-v1': ('state', 'reset', 'capacity', 'identity', 'ordering'),
           'finite_ahb_apb_v1': ('timing', 'address', 'data', 'direction', 'response', 'reset')}
CHECK = {'frame':'data','mapping':'address', 'readback':'readback','verdict':'state','strobe':'data',
         'write':'data','unstable':'timing','ready':'timing','early':'timing','reset':'reset',
         'error_start':'response','error_end':'response','response':'response','direction':'direction',
         'accept':'timing','access':'timing','setup':'timing','deadline':'timing',
         'protection':'data','duplicate':'timing'}


def evaluate(r, observation):
    """PASS refers only to the declared challenge. Do not infer unchecked dimensions."""
    axes = {k:'NOT_APPLICABLE' for k in set().union(*DOMAINS.values())}
    axes.update(compile='NOT_EXECUTED', delivery='PASS' if r['submitted'] else 'FAIL')
    status = observation.get('status')
    for key in DOMAINS.get(r['family'], ()):
        axes[key] = 'NOT_EXECUTED'
    if status in ('pass','counterexample'):
        axes['compile'] = 'PASS'
        if status == 'pass':
            for key in DOMAINS[r['family']]:
                axes[key] = 'PASS'
        else:
            for key in DOMAINS[r['family']]:
                axes[key] = 'UNKNOWN'
            key = CHECK[observation['check']]
            if key == 'readback' and r['family']=='finite_ahb_apb_v1':
                key='data'
            require(key in DOMAINS[r['family']], 'Outside challenge scope')
            axes[key]='FAIL'
    elif status == 'compile_error':
        axes['compile']='FAIL'
    elif status == 'simulation_timeout':
        axes['compile']='PASS'
        for key in DOMAINS[r['family']]:
            axes[key]='UNKNOWN'
    else:
        require(status is None, 'Unresolved observation')
    return axes


def evidence(rows, records):
    ref = {}
    for suite in ('state','transfer','events'):
        for task,name,(tb,vectors,n),src,guard in cases(rows,suite):
            key = task,name
            require(key not in ref and not guard(src), 'Unexpected case')
            ref[key]=(fingerprint(src),fingerprint(tb),fingerprint(vectors),n)
    seen, checks = {}, Counter()
    for rec in records:
        key = rec['task'],rec['case']
        source,tb,inputs,n = ref[key]
        require((source,tb,inputs)==(rec['source'],rec['bench'],rec['vectors']),
                'Changed case identity')
        tool = rec['tool']
        require(tool in ('icarus','vcs') and (*key,tool) not in seen,'Unknown or repeated observation')
        status = rec['status']
        if status == 'pass':
            require(rec['observations']==n, 'Incomplete activity')
        elif status == 'counterexample':
            require(0 <= rec['index'] < n and rec['actual'] != rec['expected']
                    and rec['check'] in CHECK, 'No functional witness')
        else:
            require(status in ('compile_error','simulation_timeout'), 'Unclassified tool response')
        if tool == 'vcs':
            require((rec['compile_exit']!=0 if status=='compile_error' else
                     rec['compile_exit']==rec['run_exit']==0),'Tool failure is not functional evidence')
        if not key[1].startswith(('qwen-','deepseek-')):
            good = key[1] in ('reference','alternate')
            require(status==('pass' if good else 'counterexample'), 'Failed control')
            checks[tool+'_legal' if good else tool+'_negative']+=1
        seen[*key,tool]=rec
    require(set(ref)=={(t,k) for t,k,tool in seen if tool=='icarus'}, 'Missing open-tool case')
    return seen,checks


def review(rows, records):
    seen, counts = evidence(rows,records)
    details = []
    for r in rows:
        key = r['task'],r['trial']
        original = r['reward']
        open_result = seen.get((*key,'icarus'))
        commercial = seen.get((*key,'vcs'))
        if open_result is None:
            require(commercial is None, 'Missing paired case')
            continue
        require(open_result['source']==r['source'],'Different submission')
        obs = commercial or open_result
        status = obs['status']
        if commercial:
            counts['overlap']+=1
            counts['different_tool_status']+=commercial['status']!=open_result['status']
        if status in ('pass','counterexample') and original is not None:
            classification = ('consistent' if (status=='pass') == bool(original)
                              else 'review_required')
        elif status=='compile_error' and r['category']=='compile_error':
            classification = 'compile_rejection_reproduced'
        else:
            classification = 'unresolved'
        counts[classification]+=1
        counts['historical_'+str(int(original) if original is not None else 'null')]+=1
        details.append(dict(trial=r['trial'],task=r['task'],source=r['source'],
                            original=original, original_category=r['category'],
                            icarus=open_result['status'],vcs=commercial['status'] if commercial else None,
                            result=classification, challenge=evaluate(r,obs)))
    return dict(counts=counts,details=details)


def reconcile(rows, directory=ROOT):
    paths = {'challenges.jsonl':'ca635e0414b1315420705b10b4db8210889d24d351e8aca2c3e9fe2cc7db9fa0',
             'bounded.jsonl':'f97625ffebc7e9258254a215f5ac63ffc0de2a639a3e93ebe30818e6a07423c6',
             'revisions.json':'f3106af5eb859aa71cf3f24cab69371760cfffbfbf4daea9436bf63f3c05c474'}
    for name,h in paths.items():
        require(ck.sha(directory/name)==h,'Different review receipt: '+name)
    with (directory/'challenges.jsonl').open() as f:
        records = list(map(json.loads,f))
    result = review(rows,records)
    by_id = {(r['task'],r['case'],r['tool']):r for r in records}
    with (directory/'bounded.jsonl').open() as f:
        proofs = list(map(json.loads,f))
    require(len({(z['task'],z['case']) for z in proofs})==len(proofs)==8,'SAT coverage')
    for z in proofs:
        wrapper,depth = {FIFO:(QUEUE,7),BANK:(REGISTER,6)}[z['task']]
        require(z['reached'] and z['depth']==depth and fingerprint(wrapper)==z['wrapper'],
                'Changed symbolic schedule')
        for tool in ('icarus','vcs'):
            rec = by_id[z['task'],z['case'],tool]
            require(z['source']==rec['source'] and
                    (z['status']=='counterexample')==bool(z['witness'])==(rec['status']=='counterexample'),
                    'Proof and simulation disagree')
    deltas = ck.read(directory/'revisions.json')
    for z in deltas:
        rec = by_id[z['task'],z['case'],z['tool']]
        require(z['source']==rec['source'] and z['before']['status']!=z['after']['status']
                and all(rec[k]==v for k,v in z['after'].items()), 'Unmatched revision')
    result['counts'].update(bounded=len(proofs),revision_changes=len(deltas))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--details',action='store_true')
    args=p.parse_args()
    rows,_=load()
    report=reconcile(rows)
    print(json.dumps(report if args.details else report['counts'],sort_keys=True,indent=2))


if __name__=='__main__':
    main()
