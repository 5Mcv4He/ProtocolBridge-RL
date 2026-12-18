"""Reconcile independent serial observations against immutable candidate sources and schedules."""
from collections import Counter
import json
from . import i2c, rffe, swd
from .audit import fingerprint, require
from .report import ck, load
from .review import ROOT, reconcile


def inventory():
    for name,src,pred in swd.cases():
        for phase in (1,9):
            yield ('swd',None,name,phase),src,pred,swd.material(phase)
    for suite,cases in [('i2c',i2c.cases),('isolate',i2c.isolated)]:
        for mode,name,src,pred in cases():
            for phase in (1,9):
                yield (suite,mode,name,phase),src,pred,i2c.material(mode,phase)
    for mode,name,src,pred in rffe.cases():
        yield ('rffe',mode,name,None),src,pred,rffe.material(mode)


def validate(records):
    grouped={}
    for (key,src,pred,(bench,vec,n)),obs in zip(inventory(),records,strict=True):
        require(key==tuple(obs.get(k) for k in ('suite','mode','case','phase_ns')) and
                obs['prediction']==pred and obs['source']==fingerprint(src) and
                obs['bench']==fingerprint(bench) and obs['vectors']==fingerprint(vec),
                'Different simulation or control')
        if pred=='pass':
            require(obs['status']=='pass' and obs['observations']==n,'Incomplete pass')
        else:
            require(pred in ('compile_error','counterexample') and obs['status']=='counterexample'
                    and 0<=obs['index']<n and obs['expected']!=obs['actual'],'Missing witness')
        if key[0]=='isolate':
            check='payload' if key[2]=='payload_only' else 'reset'
            require(obs['check']==check,'Defect masked')
        grouped.setdefault(key[:3],[]).append(obs)
    return grouped


def report():
    path=ROOT/'serial.jsonl'
    require(ck.sha(path)=='0ccaf8ed02c6ad9e701221b5e62da40dd9053bcd4821fd8a836111223b55d460','Receipt drift')
    group=validate(map(json.loads,path.read_text().splitlines()))
    rows,_=load()
    old={z['trial'] for z in reconcile(rows)['details']}
    by_trial={r['trial']:r for r in rows}
    receipts=[]
    for (domain,mode,key),records in group.items():
        if key not in by_trial:
            continue
        row=by_trial[key]
        require(key not in old and row['submitted'] and all(z['source']==row['source']
                for z in records),'Unbound or overlapping delivery')
        receipts.append(dict(trial=key,task=row['task'],domain=domain,original=row['category'],
                             reward=row['reward'],checks=[z.get('check','pass') for z in records]))
    return dict(deliveries=len(receipts),combined=len(old)+len(receipts),
                status=Counter(x['original'] for x in receipts),details=receipts)


if __name__=='__main__':
    print(json.dumps(report(),indent=2))


def industrial():
    """Join only byte-identical cases. A compiler rejection has no event index."""
    path=ROOT/'serial-vcs.jsonl'
    require(ck.sha(path)=='a47f90347020adfe1b9b3dcdd393b2a1e308a2594aabd246cecdc06718e0f956','Industrial drift')
    opened=validate(map(json.loads,(ROOT/'serial.jsonl').read_text().splitlines()))
    def key(z):
        return tuple(z[k] for k in ('case','source','bench','vectors'))
    index={key(z):z for records in opened.values() for z in records}
    checked=set()
    totals=Counter()
    for obs in map(json.loads,path.read_text().splitlines()):
        identity=key(obs)
        require(identity not in checked,'Duplicate control')
        checked.add(identity)
        expected=index[identity]
        totals[obs['status']]+=1
        totals['bench_seconds']+=obs['elapsed']
        if obs['compile_exit']:
            require(obs['status']==expected['prediction']=='compile_error' and obs['diagnostic']=='ICPD'
                    and 'run_exit' not in obs and 'terminal' not in obs,'False compile credit')
            continue
        require(obs['run_exit']==0 and all(obs.get(k)==expected.get(k) for k in
                ('status','index','expected','actual','check','observations')),'Different observation')
        if 'terminal' in obs:
            vip=obs['terminal']
            legal=obs['case']=='alternate'
            require(vip['phase']=='terminal' and vip['source_sha256']==obs['source']
                    and vip['task_id']==f"i2c_sink_{expected['mode']}_v1"
                    and vip['compile_exit']==vip['simulation_exit']==0 and vip['reward']==int(legal),
                    'Wrong terminal binding')
            if legal:
                require(vip['verification_complete'] and vip['activity']['items']>0,'Missing activity')
            else:
                require(obs['case']=='payload_only' and vip['first_failure']=='item identity or order',
                        'Missing payload witness')
            totals['terminal_seconds']+=vip['compile_seconds']+vip['simulation_seconds']
            totals['terminal']+=1
    return totals
