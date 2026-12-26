"""Can a restricted edit grammar and public examples solve the joint-patch task?"""
import itertools
import json
from collections import Counter
from pathlib import Path
import re
import sys
from . import contest,systems,paired,replication,judge
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write
from ..archive import save
from .holdout import REPORT


def faults(line):
    """Enumerate all single polarity edits, without a privileged list of sites."""
    lhs,expr=line.split(' = ',1)
    for m in re.finditer(r'(?<![\w\x27])([~!]?)\b[a-zA-Z_]\w*\b',expr):
        for op in ([''] if m[1] else ['!','~']):
            yield lhs+' = '+expr[:m.start()]+op+expr[m.start()+len(m[1]):]


def initial(task):
    # Only visible content. Drop everything before the last module header.
    prompt=task['prompt']
    src=prompt[prompt.rindex('module target'):].split('endmodule',1)[0]+'endmodule'
    drafts=prompt.splitlines()[-3::2]
    names=[s.split()[1] for s in drafts]
    require(len(set(names))==2 and all(d==systems.statement(src,k) for d,k in zip(drafts,names)),
            'Draft missing')
    require(pin(src)==task['source'] or pin(src+'\n')==task['source'],'Draft identity')
    return (src if pin(src)==task['source'] else src+'\n'),drafts,names


def pools(task,generated):
    src,drafts,names=initial(task)
    raw=set()
    for answer in generated:
        r=paired.extract(answer,names,src)
        if r:
            raw.add(tuple(r))
    by_line=[{v[j] for v in raw} for j in (0,1)]
    edits=[sorted(set(faults(line))) for line in drafts]
    candidates={}
    for key,items in [('raw',raw),('splice',itertools.product(*by_line)),('search',itertools.product(*edits))]:
        group={}
        for pair in items:
            text=src
            for d,k,line in zip(drafts,names,pair,strict=True):
                require(judge.allowed(line,k,src),'Rejected grammar construction')
                text=text.replace(d,line)
            group[pin(text)]=text
        candidates[key]=group
    return candidates


def generate(series,inputs):
    if series=='twin':
        objects=systems.targets
        cases=paired.pairs()
    else:
        objects=replication.systems
        cases=replication.build()
    for group,c,g,_ in objects():
        tasks={}
        for index,t in enumerate(cases['test']):
            if t['mode']!='system' or t['object']!=c.family:
                continue
            raw=[inputs[f'{series}-{s}-{a}'][index] for s in (712,942) for a in ('constant','joint')]
            require(all(x['id']==t['id'] for x in raw),'Generation drift')
            tasks[t['id']]=pools(t,[r['text'] for r in raw])
        require(len(tasks)==4,'Incomplete starts')
        yield group,c,g,tasks


def choose(scores,keys):
    viable=[k for k in keys if scores[k].get('status')=='measured']
    return min(viable,key=lambda k:(scores[k]['mismatches'],k),default=None)


def evaluate(c,g,tasks):
    srcs={k:v for pool in tasks.values() for candidates in pool.values() for k,v in candidates.items()}
    grid=g.steps.material(c,'public')[1].splitlines()
    width=sum(w for w,name in c.outputs)
    expected=[s[-width:] for s in grid]
    scores={}
    for sha,src in sorted(srcs.items()):
        profile=contest.profile(c,src,grid)
        candidate=profile.pop('values',None)
        if candidate is not None:
            profile.update(mismatches=sum(x!=y for x,y in zip(candidate,expected,strict=True)),
                           signature=pin(str(candidate)))
        scores[sha]=profile
    # Commit to a single hypothesis per problem before any hidden scoring.
    selections={i:{k:dict(files=sorted(group),selected=choose(scores,group)) for k,group in row.items()}
                for i,row in tasks.items()}
    for sha,src in sorted(srcs.items()):
        verdict=[systems.check(g,src,k) for k in ('terminal','heldout')]
        scores[sha].update(results=[x['category'] for x in verdict],
                           success=all(x['reward']==1 for x in verdict))
    return dict(object=c.family,grid=pin(str(grid)),scores=scores,selections=selections)


def summary(records):
    stats={}
    seen=set()
    for r in records:
        d=r['scores']
        for key,group in r['selections'].items():
            require(key not in seen,'Repeated start')
            seen.add(key)
            for arm,v in group.items():
                index=v['selected']
                keys=v['files']
                require(index==choose(d,keys) and keys==sorted(set(keys)),'Selection changed')
                solved=index is not None and d[index]['success']
                matched=[k for k in keys if d[k].get('mismatches')==0]
                for name in ('all',r['series'],r['group']):
                    sub=stats.setdefault(name,{}).setdefault(arm,Counter())
                    sub.update(n=1,candidates=len(keys),offered=index is not None,success=solved,
                        possible=any(d[k]['success'] for k in keys),public_fit=bool(matched),
                        ambiguous=len(matched)>1,false_accept=bool(matched) and not solved,
                        incomplete=any(not d[k]['success'] for k in matched))
    require(len(records)==20 and len(seen)==80,'Task drift')
    return stats


def audit(records,get,validate):
    for key in ('twin','other'):
        models={r['run']:r['result']['rows'] for r in get(key+'.ndjson.gz')}
        observed=[r for r in records if r['series']==key]
        for (group,c,g,tasks),r in zip(generate(key,models),observed,strict=True):
            require(group==r['group'] and c.family==r['object'],'Object mismatch')
            corpus={k for row in tasks.values() for v in row.values() for k in v}
            require(corpus==r['scores'].keys(),'Different candidates')
            for task,opts in tasks.items():
                for name,pool in opts.items():
                    require(sorted(pool)==r['selections'][task][name]['files'],'Pool mismatch')
            if validate:
                require(dict(series=key,group=group,**evaluate(c,g,tasks))==r,'Search disagrees')
    return summary(records)


if __name__=='__main__':
    from time import monotonic
    cache=Path(sys.argv[1])
    cache.mkdir(exist_ok=True)
    records=[]
    for key in ('twin','other'):
        for group,c,g,tasks in generate(key,contest.pool(key)):
            start=monotonic()
            file=cache/(c.family+'.json')
            if not file.exists():
                result=evaluate(c,g,tasks)
                write(file,dict(series=key,group=group,**result))
            records.append(read(file))
            print(c.family,len(records[-1]['scores']),round(monotonic()-start,2),flush=True)
    print(summary(records)['all'])
    save(REPORT/'search.ndjson.gz',records)
