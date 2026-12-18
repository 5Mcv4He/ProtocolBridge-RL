"""Separate observed feedback from independent public-schedule reproductions."""
import argparse
from collections import Counter
import json
from pathlib import Path

from . import effects, pinpoint as pp, study
from .audit import fingerprint,require
from .report import buckets
from task_families.uart_spool_v1.generate import TASKS,policy
from task_families.uart_spool_v1.oracle import material


def samples(data):
    start=data['initial']['queue.sv']
    current=start
    for event in data['trace']:
        if not event['executed']:
            continue
        action=event['action']
        obs=event['observation']
        if action['tool']=='edit':
            current=action['content']
        if action['tool']!='test':
            continue
        require(fingerprint(current)==obs['source_sha256'],'Wrong test input')
        yield event['action_index'],current,obs,event['observation_delivered']


def independent(record, prefix):
    """A new researcher experiment, never an input to the agent."""
    slot=record['slot']
    require(slot['task']==TASKS[0].key,'Unqualified object')
    inputs=material(TASKS[0],142)
    for i,src,obs,delivered in samples(record):
        result=dict(trial=slot['trial'],action=i,source=fingerprint(src),status='excluded',
                    original=obs['status'],delivered=delivered)
        if not policy(src):
            result.update(pp.simulate(prefix,inputs,src))
        yield result


def stream(rows):
    for r in rows:
        yield study.v.read(study.ROOT/'pin'/(r['trial']+'.json'))


def annotate(record, observations):
    slot=record['slot']
    repeated=changed=present=seen=initial=0
    prev=None
    checks=Counter()
    stages=[]
    for (i,src,obs,delivered),item in zip(samples(record),observations,strict=True):
        require((slot['trial'],i,fingerprint(src),obs['status'],delivered)==
                tuple(item[k] for k in ('trial','action','source','original','delivered')),
                'Mismatched independent replay')
        diff=obs.get('first_difference')
        if diff is not None:
            require(slot['signal'] and obs['status']=='FAIL','Unexpected observation')
            present+=1
            seen+=int(delivered)
        check=item.get('check')
        signature=None
        if item['status']=='counterexample':
            signature=tuple(item[k] for k in ('index','check','expected','actual'))
            checks[check]+=1
            if signature==(5,'valid','0','1'):
                initial+=1
            if prev and prev[0]==signature:
                repeated+=1
                changed+=int(prev[1]!=src)
        prev=(signature,src)
        stages.append(dict(i=i,visible=diff if delivered else None,
                           probe=signature or item['status']))
    return dict(repeated=repeated,changed_repeats=changed,visible=seen,produced=present,
                flush_valid=initial,signals=checks,stages=stages)


def analyze(rows, observations):
    stats={}
    per_trial={}
    for data in stream(rows):
        key=data['slot']['trial']
        per_trial[key]=annotate(data,observations.get(key,[]))
    require(set(observations)<=set(per_trial),'Extra probe')
    for group,g in buckets(rows,'origin').items():
        for flag,items in buckets(g,'signal').items():
            require(len(items)==2 and {r['repeat'] for r in items}=={0,1},'Missing repetition')
            selected=[per_trial[r['trial']] for r in items]
            s=effects.summarize(items)
            for field in ('repeated','changed_repeats','visible','produced','flush_valid'):
                s[field]=sum(x[field] for x in selected)
            stats[group+('-pin' if flag else '-category')]=s
    require(len(stats)==4,'Incomplete cells')
    return dict(total=effects.summarize(rows),cells=stats,trials=per_trial)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    args=parser.parse_args()
    rows=study.review(study.ROOT/'pin')
    if args.simulate:
        for doc in stream(rows):
            for result in independent(doc,args.prefix):
                print(json.dumps(result,sort_keys=True),flush=True)
    else:
        probe=study.ROOT/'pin-traces.jsonl'
        records=list(map(json.loads,probe.read_text().splitlines()))
        print(json.dumps(analyze(rows,buckets(records,'trial')),indent=2))
