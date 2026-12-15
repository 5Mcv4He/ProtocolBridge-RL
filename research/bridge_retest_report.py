"""Summarize a supplementary challenge without treating it as a historical regrade."""
from collections import Counter
from hashlib import sha256
import json
from research import bridge_history_probe as probe, bridge_observer as observer
from scripts.legacy_score_v1 import require, read, sha


def recheck(manifest, config, directory):
    """Check all unmodified VCS archives, with job launch disabled."""
    plan = probe.design(manifest)
    require(plan == read(probe.BASE/'sequence-plan.json'), 'Frozen materials differ')
    observations = read(probe.BASE/'sequence-observations.json')['results']
    for label, raw in probe.inputs(manifest).items():
        info, log = probe.acquire(raw, label, plan, config, directory/label, False)
        require(dict(info, **observer.replay(log.read_text())) == observations[label],
                'Different raw observation')
    return audit()


def audit():
    base=probe.BASE
    plan=read(base/'sequence-plan.json')
    result=read(base/'sequence-observations.json')
    matrix=result['results']
    err=read(base/'sequence-precheck.json')
    old=probe.TB.read_bytes().replace(b'[2:0] pprot;',b'[3:0] pprot;')
    require(err['failed_bench']==sha256(old).hexdigest() and
            err['candidate']==plan['sources']['reference'] and
            err['compile_exit']==255 and err['simulations']==0 and err['reward'] is None,
            'Lost initial observer failure')
    history=base/'registry/history.jsonl'
    require(result['inputs']==sha(base/'sequence-plan.json') and result['models']==0 and
            plan['bench']==sha(probe.TB) and plan['history']==sha(history) and
            result['collector']==sha(probe.__file__) and result['observer']==sha(observer.__file__),
            'Different stimulus, observer or historical ledger')
    require(len(matrix)==len({j['archive'] for j in matrix.values()})==plan['max_builds']==27
            and set(matrix)==set(plan['sources']),'Missing controls or reused evidence')
    lines=[json.loads(s) for s in history.read_text().splitlines()]
    counts={'old_pass':Counter(),'old_fail':Counter()}
    cases={}
    controls={k:v.encode() for k,v in probe.controls()}
    for label,job in matrix.items():
        require(job['source']==plan['sources'][label] and job['compile_exit']==job['simulation_exit']==0
                and job['vcs']=='O-2018.09-SP2_Full64','Invalid build')
        signature=job['first_violation']
        if signature is None:
            if job['unresolved']:
                require(job['end']=='WATCHDOG','Unclassified end')
                signature='undetermined'
            else:
                require(job['end']=='CAPTURE_DONE' and job['cancellations']==list(observer.CUTS.values())
                        and job['write_cross']==48 and job['stats']=={'completions':100,'retired':98},
                        'Missing obligations')
                signature='no_violation_in_slice'
        else:
            require(0<job['cycle']<=job['cycles'] and job['transaction'] in observer.ORDER,
                    'Missing violation location')
        if label in controls:
            expected={'reference':'no_violation_in_slice','reordered':'no_violation_in_slice',
                      'address_first_zero':'data'}.get(label,label)
            require(signature==expected and job['source']==sha256(controls[label]).hexdigest() and
                    job['bank']==sha256(controls[label]+b'\n'+probe.TB.read_bytes()).hexdigest(),
                    'Wrong fixed control')
            continue
        origin=lines[int(label)-1]
        require(int(label)>0 and origin['manifest']==plan['manifest'] and origin['line']==int(label) and
                origin['task']=='axil_to_apb4_001' and origin['reward'] in (0,1),'Unmatched history')
        counts['old_pass' if origin['reward'] else 'old_fail'][signature]+=1
        cases[label]=dict(episode=origin['episode'],historical=origin['category'],
                          new_observation=signature,source=job['source'])
    require(len(cases)==21,'Changed historical coverage')
    return dict(rollouts_added=0,counts=counts,records=cases,
                compile_seconds=sum(v['compile_seconds'] for v in matrix.values()),
                simulation_seconds=sum(v['simulation_seconds'] for v in matrix.values()))


if __name__=='__main__':
    print(json.dumps(audit(),indent=2))
