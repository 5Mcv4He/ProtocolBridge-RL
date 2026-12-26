"""A separately versioned SWD diagnostic, independent of original random schedules."""
from collections import Counter
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from task_families.read_collector import design,score
from research.phase_vi.assets import pin,require
from . import probes,systems,contracts,search,contest
from .holdout import REPORT
from ..archive import save

METHOD='collector-return-v2'


def frame(mode,ack,fault=None,word=0xBA5E0167):
    # Build one transaction from the field boundaries, without the DUT's state machine.
    valid=ack in (1,2)
    stop=38 if mode=='padded' or ack==1 else 5
    yield (1,1,1,0),0
    yield (0,1,0,1),0
    for j in range(1,stop+1):
        released=j in (1,stop)
        owned=int(not released)^int(j==fault)
        line=1
        if 2<=j<=4:
            line=ack>>(j-2)&1
        elif 5<=j<=36:
            line=word>>(j-5)&1
        elif j==37:
            line=word.bit_count()%2 ^ int(fault=='parity')
        reset=int(fault=='cancel' and j==stop)
        failed=not valid or isinstance(fault,int) or fault=='parity' and ack==1
        expected=0
        if j==stop and not reset:
            expected=(1<<34) | (int(ack==2 and not failed)<<33) | (int(failed)<<32)
            if not failed and ack==1:
                expected|=word
        yield (reset,int(j==stop),owned,line),expected


def transactions(c):
    for ack in (2,0,1,3,4,5,6,7):
        last=38 if c.mode=='padded' or ack==1 else 5
        for fault in [None,'cancel',*range(1,last+1),*(['parity'] if last==38 else [])]:
            yield list(frame(c.mode,ack,fault))


def material(c):
    records=[]
    for episode in transactions(c):
        for perturb in ([0,1] if c.observer else [0]):
            for i,(args,out) in enumerate(episode):
                text=''.join(map(str,args))
                if c.observer:
                    active=int(perturb and i==len(episode)-1)
                    got=out^(active<<33)
                    records.append(text+format(got,'035b')+str(active))
                else:
                    records.append(text+format(out,'035b'))
    return records


def observe(c,src,lines):
    ports=(SimpleNamespace(inputs=c.inputs+[(w,'got_'+n) for w,n in c.outputs],outputs=[(1,'bad')])
           if c.observer else c)
    values,_=probes.observe(ports,src,lines)
    width=1 if c.observer else 35
    diffs=[i for i,(a,b) in enumerate(zip(values,lines,strict=True)) if a!=b[-width:]]
    return dict(edges=len(lines),differences=len(diffs),first=next(iter(diffs),None),trace=pin(str(values)),
                clean_wait=all(i>=(40 if c.mode=='padded' else 7) for i in diffs))


def replay_history(objects):
    by_task={c.name:c for c in objects}
    events=[]
    grades={}
    for path in sorted((REPORT.parents[1]/'phase-v/capture/sessions').glob('history-collector-v1-*/records.jsonl')):
        for j,line in enumerate(path.read_text().splitlines()):
            rec=json.loads(line)
            c=by_task[rec['task']['task_id']]
            g=contracts.verifier('read_collector',c)
            lines=material(c)
            def measure(src):
                key=c.name+'/'+pin(src)
                if key not in grades:
                    check=systems.check(g,src,'public')
                    item=dict(contract=c.name,artifact=pin(src),public=check['category'])
                    if check['category'] in ('pass','transition_mismatch'):
                        item.update(observe(c,src,lines))
                        if not item['differences'] or check['reward']==1:
                            item['extra']=[systems.check(g,src,role)['category'] for role in ('terminal','heldout')]
                    grades[key]=item
                return key
            edits=[measure(e['action']['content']) for e in rec['trace'] if e['executed'] and
                   isinstance(e['action'],dict) and e['action'].get('tool')=='edit']
            end=measure(rec['submission']) if rec.get('submission') else None
            events.append(dict(batch=path.parent.name,index=j,contract=c.name,record=pin(line),
                               edits=edits,submitted=end,original=rec.get('terminal',{}).get('reward')))
    require(len(events)==36,'Historical session drift')
    return dict(events=events,files=grades)


def qualify():
    objects=list(design.objects())
    meta={}
    for c in objects:
        vectors=material(c)
        checks={key:observe(c,c.source(key),vectors) for key in design.LEGAL}
        require(all(not x['differences'] for x in checks.values()),'Legal design rejected')
        wrong=observe(c,c.source('opposite'),vectors)
        require(wrong['differences']>0,'No protocol witness')
        reports={}
        for stage in score.STAGES:
            raw=list(score.predict(c,score.drivers(stage)))
            reports[stage]=dict(samples=len(raw),retry=sum(v[1] for v in raw))
        meta[c.name]=dict(grid=pin(str(vectors)),legal=checks,opposite=wrong,original=reports)
    return meta


def rescore(records,raw):
    swd,=[r for r in records if r['object']=='swd']
    _,c,g,tasks=next(r for r in search.generate('twin',raw) if r[1].family=='swd')
    lines=material(c)
    measurements={}
    decisions={}
    for task,groups in tasks.items():
        candidates=groups['search']
        original=swd['selections'][task]['search']['selected']
        viable=[s for s in candidates if swd['scores'][s].get('mismatches')==0]
        for key in viable:
            if key not in measurements:
                measurements[key]=observe(c,candidates[key],lines)
        seen=[k for k in viable if measurements[k]['clean_wait']]
        restored=[k for k in seen if not measurements[k]['differences']]
        ids=[original,min(seen,default=None),min(restored,default=None)]
        decisions[task]=dict(selected=ids,counts=list(map(len,[viable,seen,restored])),
             accepted=[bool(s and swd['scores'][s]['success']) for s in ids])
    return dict(readings=measurements,decisions=decisions)


def study(records,raw):
    return dict(version=METHOD,controls=qualify(),history=replay_history(list(design.objects())),
                replay=rescore(records,raw))


def report(result):
    items=result['history']['files']
    sampled=[x for x in items.values() if 'differences' in x]
    sessions=result['history']['events']
    end=[items[x['submitted']] for x in sessions if x['submitted']]
    return dict(cases=len(sessions),edits=sum(len(x['edits']) for x in sessions),
        submitted=len(end),classes=dict(Counter(x['public'] for x in items.values())),
        measured=len(sampled),passing=sum(x['differences']==0 for x in sampled),
        passed_public_failed_panel=sum(x['public']=='pass' and x['differences']>0 for x in sampled),
        old_success=sum(x['original']==1 for x in sessions),
        success_disagrees=sum(x['original']==1 and items[x['submitted']].get('differences')!=0 for x in sessions),
        search=[sum(t['accepted'][j] for t in result['replay']['decisions'].values()) for j in range(3)])


if __name__=='__main__':
    import gzip
    records=list(map(json.loads,gzip.open(REPORT/'search.ndjson.gz')))
    result=study(records,contest.pool('twin'))
    print(report(result))
    save(REPORT/'return.ndjson.gz',[result])
