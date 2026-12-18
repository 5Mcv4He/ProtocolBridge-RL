"""One supplementary review track per original submission. No reward substitution."""
from argparse import ArgumentParser
from collections import Counter
import json
from . import (activation, aperture, credit, endpoints, hold, logic, mux, probes, review,
               rules, serial_review)
from .audit import fingerprint,require
from .report import load, ck

PINS={
    'half-open':'ab48cda69987574a710f51b7a7111baf3deb8bb0f6aacf8627308ecc6ae0db71',
    'half-vcs':'fdadb99e4082ad3242eadf1866fe93ff833a8ad2e5c5708e7f72c97bdbdbc01b',
    'router-vcs':'f594b785854a551c7ab1c86aad018c837b524f37c63372050094cba327d46f0d',
    'mux-vcs':'462dcbe4bb3de317515214dcae2245a271dae51af8ebaf5b0f44eb9a92c15ce2',
    'activation':'13fe6d203837a10033557f6f72aa22d001fff946572ca3436b05f87b630045d3',
    'mux':'d1a32fbe0359e9ab32337b2adf9e186fc49d3dfad92f1f49b94b950ac5a212e5',
    'credit':'37789112992eedabcc855998636ee9c847fcc4802dbf62b3eb9a5bf3cd5a172d',
    'router-toggle':'e8dbe1ae3f574521533e64da95f2a059423720038e1510f74825db132f9a3aa2',
}


def read(name):
    path=review.ROOT/(name+'.jsonl')
    if name in PINS:
        require(ck.sha(path)==PINS[name],'Receipt drift '+name)
    return list(map(json.loads,path.read_text().splitlines()))


def observe(r,task,key,mat,src):
    require((task,key,fingerprint(src),fingerprint(mat[0]))==
            tuple(r[k] for k in ('task','case','source','bench')) and
            (not mat[1] or r['vectors']==fingerprint(mat[1])),'Different replay')
    if r['status']=='counterexample':
        require(0<=r['index']<mat[2] and r['actual']!=r['expected'],'No witness')
    elif r['status']=='pass':
        require(r['observations']==mat[2],'Incomplete')
    else:
        require(r['status']=='compile_error','Unknown result')
    return r.get('check',r['status'])


def records():
    rows,_=load()
    by_id={r['trial']:r for r in rows if r['submitted']}
    checked={}
    def add(key,method,evidence):
        require(key in by_id and key not in checked,'Missing or overlapping origin')
        row=by_id[key]
        checked[key]=dict(trial=key,task=row['task'],source=row['source'],original=row['category'],
                          reward=row['reward'],method=method,evidence=evidence)
    for r in review.reconcile(rows)['details']:
        add(r['trial'],'pin_ledger',[r['icarus'],r['vcs']])
    serial_review.industrial()
    for r in serial_review.report()['details']:
        add(r['trial'],'serial',r['checks'])
    for (task,k,mat,src,category),r in zip(credit.cases(),read('credit'),strict=True):
        check=observe(r,task,k,mat,src)
        if category is not None:
            add(k,'credits',check)
        else:
            require(check==('pass' if k=='retire' else 'aw_credits'),'Missing credit control')
    for r in probes.review():
        require(r['agree'],'Diagnostic discrepancy')
        add(r['trial'],'finite_activation',r['outcome'])
    for r in rules.review():
        add(r['trial'],'sample_pairs',r['correct'])
    for module,key in [(logic,'logic'),(endpoints,'endpoints')]:
        items=read(key)
        result=module.validate(items)
        for r in items:
            if r['case'] in by_id:
                add(r['case'],key,r['status'])
        for trial,observations in result.get('sequences',{}).items():
            add(trial,'frame_relations',observations)
    for r in hold.observations():
        add(r['trial'],'pin_constraints',r['miss'])
    aperture.reconcile()
    for r in read('router-toggle'):
        if r['case'] in by_id:
            add(r['case'],'aperture',r.get('check',r['status']))
    for (c,k,src,req),r in zip(mux.entries(),read('mux'),strict=True):
        check=observe(r,c['task_id'],k,mux.material(c),src)
        if req:
            require(req==r['status'],'Routing control lost')
        else:
            add(k,'target_isolation',check)
    sequences={}
    for (row,label,mat,src),r in zip(activation.cases(),read('activation'),strict=True):
        k=row['trial']
        require(r['artifact']==row['source'] and r['control']==label,'Stimulus mismatch')
        check=observe(r,row['task'],k,mat,src)
        if label=='submission':
            add(k,'site',check)
        else:
            require(r['status']==('pass' if label in ('legal','reference') else 'counterexample'),
                    'Missing observed discrimination')
            if label not in ('legal','injected'):
                sequences.setdefault(k,{})[label]=check
    for k,checks in sequences.items():
        require(len(checks)==3,'Incomplete stimulus review')
        add(k,'stimulus',checks)
    require(checked.keys()==by_id.keys(),'Unexamined submission')
    return list(checked.values())


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--rows',action='store_true')
    args=p.parse_args()
    items=records()
    if args.rows:
        for record in items:
            print(json.dumps(record,sort_keys=True))
    else:
        print(json.dumps(dict(count=len(items),original=Counter(str(int(r['reward'])) if r['reward'] is not None else 'null' for r in items),
                              tracks=Counter(r['method'] for r in items)),indent=2))
