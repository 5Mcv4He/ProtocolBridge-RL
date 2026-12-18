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
