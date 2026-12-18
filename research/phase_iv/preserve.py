"""What does fixing the first observable mismatch leave broken?

This post hoc census uses the public tests only. Unexecuted model tests are
never backfilled. Isolated rows and realized serial edges remain separate.
"""
from collections import Counter
import json

from . import budget, audio_delta as delta
from .audio_suite import inventory, check, require, fingerprint


def versions(doc):
    current = doc['initial'][doc['task']['deliverable']]
    yield 0,current
    for e in doc['trace']:
        if e['executed'] and e['action']['tool']=='edit':
            current = e['action']['content']
            yield e['action_index'],current
    if doc['audit']['submitted']:
        require(current==doc['submission'],'Wrong last revision')


def compare(p,current,edit,first):
    r = delta.delta(p,current,edit)
    if 'broken' not in r:
        return r
    obs = check.first_error(p,'public',check.parse(current.encode()))
    require(obs['status']=='counterexample','Public failure does not reproduce')
    serial,local = check.table(p,'public')
    pins,_,goal,_ = (serial+local)[obs['index']]
    # Holding prior state fixed measures the same input. It does not assume
    # the new program reaches that state via the same sequence.
    args = dict(zip(delta.c.INPUTS,pins))
    output = tuple(check.logic.evaluate(t,args) for t in check.parse(edit.encode()))
    return dict(r,first=first,domain=obs['check'],same_input_fixed=output==goal)


def review(doc):
    p = inventory()[doc['slot']['task']]
    seq = dict(versions(doc))
    values = list(seq.values())
    before = values[0]
    initial = delta.behavior(before)
    require(initial is not None and initial!=delta.goal(p),'Wrong initial case')
    changes = []
    recent = None
    for e in doc['trace']:
        if not e['executed']:
            continue
        i = e['action_index']
        if i in seq:
            text = seq[i]
            if recent is not None and before!=text:
                changes.append(dict(edit=i,**compare(p,before,text,recent)))
                recent = None
            before = text
        elif e['action']['tool']=='test':
            status = e['observation']['status']
            value = delta.behavior(before)
            require(e['observation']['source_sha256']==fingerprint(before)
                    and status==('INVALID' if value is None else 'PASS' if value==delta.goal(p) else 'FAIL'),
                    'Public simulation and bit planes differ')
            recent = i if status=='FAIL' and e['observation_delivered'] else None
    last = None
    if 'submission' in doc:
        value = delta.behavior(before)
        require(doc['audit']['reward']==(None if value is None else int(value==delta.goal(p))),
                'Terminal simulation and bit planes differ')
        last = delta.delta(p,values[0],before)
    return dict(trial=doc['slot']['trial'],origin=doc['slot']['origin'],arm=doc['slot']['arm'],
                final=last,changes=changes)


def census(rows):
    z = Counter()
    for r in rows:
        z['records'] += 1
        if r['final'] and 'broken' in r['final']:
            z['comparable']+=1
            z['damaged']+=int(r['final']['broken']>0)
        for ch in r['changes']:
            z['first_changed_after_fail'] += 1
            if 'broken' not in ch:
                z['invalid'] += 1
                continue
            if ch['same_input_fixed']:
                z['fixed'] += 1
                z['broke_other'] += int(ch['broken']>0)
                z['complete'] += int(ch['after']==0)
    return z


if __name__=='__main__':
    rows = [review(d) for _,d in budget.records('stereo-budget')]
    print(json.dumps({label:census([r for r in rows if label in (r['origin'],r['arm'],'all')])
                      for label in ['all','T2','T4',*delta.c.FAULTS]},indent=2,sort_keys=True))
