"""Post-decision holdout. Two gates now depend on different physical quantities."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
from random import Random
import re
import sys
from . import whole,pins,interval,coupled,reorder
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write

SYSTEMS={
 'pulse':(('amplitude','in_band',23,28,33),('duration','good_width',2,5,9),
"""wire [5:0] amplitude = d[5:0];
reg [5:0] duration;
reg [9:0] qualified;
@BODY@
always @(posedge clk) begin
 if (rst) begin duration <= 0; qualified <= 0; end
 else if (d[15]) begin
   if (in_band) begin
     if (duration != 63) duration <= duration + 1;
   end else begin
     if (good_width) qualified <= qualified + 1;
     duration <= 0;
   end
 end
end
assign y = {qualified,duration};"""),
 'retry':(('channel','eligible',8,14,18),('age','may_retry',1,5,8),
"""wire [5:0] channel = d[5:0];
reg [5:0] age;
reg waiting, replay;
reg [7:0] attempts;
@BODY@
always @(posedge clk) begin
 if (rst) begin age <= 0; waiting <= 0; replay <= 0; attempts <= 0; end
 else begin
   replay <= 0;
   if (!waiting) begin
     if (d[15] && eligible) waiting <= 1;
   end else if (d[14] || age == 63) begin age <= 0; waiting <= 0; end
   else begin
     age <= age + 1;
     if (d[13] && may_retry) begin replay <= 1; attempts <= attempts + 1; end
   end
 end
end
assign y = {attempts,waiting,replay,age};""")
}
MODES={'aligned':(False,'bb'),'reversed':(True,'bb'),'direct':(False,'ii'),'mixed':(True,'bi')}


def source(obj,v,damage=0,alt=False,delta=(0,0)):
    first,second,body=SYSTEMS[obj]
    lines=[]
    for j,(x,name,lo,*ends) in enumerate((first,second)):
        hi=ends[v]+delta[j]
        expr=f'{x} >= {lo} && {x} <= {hi}'
        if damage & (1<<j):
            expr=f'{x} == {lo}'
        elif alt:
            expr=f'{x} < {hi+1} && {x} >= {lo}'
        lines.extend([f'wire {name};',f'assign {name} = {expr};'])
    return whole.HEADER+'\n'+body.replace('@BODY@','\n'.join(lines))+'\nendmodule'


def data():
    rows=[]
    for obj,(a,b,_) in SYSTEMS.items():
        for v in (0,1):
            draft=source(obj,v,3)
            for mode,(flip,roles) in MODES.items():
                desc=[reorder.describe(x,p,v,role) for (x,*p),role in zip((a,b),roles,strict=True)]
                prompt=draft+'\n'+'\n'.join(desc[::-1] if flip else desc)+reorder.instruction()
                rows.append(dict(id=f'{obj}/{v}/{mode}',prompt=prompt,starter=pin(draft)))
    require(len({t['starter'] for t in rows})==2 and len({t['prompt'] for t in rows})==16,'Bad pairs')
    return dict(test=rows)


def stimulus(seed):
    rng=Random(seed)
    for size in (1,2,5,6,9,10,64,72):
        for x in (22,23,28,29,33,34):
            yield 1,0
            for j in range(size):
                yield 0,32768+x
            yield 0,32768
    for channel in range(64):
        yield 1,0
        yield 0,32768+channel
        for i in range(13):
            yield 0,8192+rng.randrange(64)
    for i in range(1024):
        yield int(i%333==0),rng.randrange(65536)


def oracle(obj,v,seq):
    a,b,_=SYSTEMS[obj]
    first=range(a[2],a[3+v]+1)
    second=range(b[2],b[3+v]+1)
    for reset,d in seq:
        if reset:
            busy=sent=ticks=total=0
        elif obj=='pulse':
            if d&32768:
                if d%64 in first:
                    ticks=min(63,ticks+1)
                else:
                    total=(total+(ticks in second))%1024
                    ticks=0
        elif obj=='retry':
            sent=0
            if not busy:
                busy=int(bool(d&32768) and d%64 in first)
            elif d&16384 or ticks==63:
                busy=ticks=0
            else:
                sent=int(bool(d&8192) and ticks in second)
                total=(total+sent)%256
                ticks+=1
        yield total*64+ticks if obj=='pulse' else total*256+busy*128+sent*64+ticks


@lru_cache(None)
def truth(obj,v,k):
    return list(oracle(obj,v,stimulus(k)))


@lru_cache(None)
def trace(text,k):
    try:
        return pins.simulate(whole.ports.strip_comments(text),list(stimulus(k)))[0]
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
            raise


def check(obj,v,text):
    if not whole.permitted(text):
        return dict(category='invalid')
    errors=[]
    for k in (3846,339):
        observed=trace(text,k)
        if observed is None:
            return dict(category='compile_or_unknown')
        errors.append(sum(a!=b for a,b in zip(observed,truth(obj,v,k),strict=True)))
    return dict(errors=errors,category='mismatch' if any(errors) else 'pass')


def controls():
    used={tuple(map(int,z)) for r in coupled.training()[0]['single']
          for z in re.findall(r'>= (\d+) && \w+ <= (\d+)',r['answer'])}
    results=[]
    for obj,(a,b,_) in SYSTEMS.items():
        for v in range(2):
            require(not any((x[2],x[3+v]) in used for x in (a,b)),'Training repeat')
            variants=[source(obj,v),source(obj,v,alt=True),source(obj,1-v)]
            variants.extend(source(obj,v,f) for f in (1,2,3))
            variants.extend(source(obj,v,delta=d) for d in ((1,0),(-1,0),(0,1),(0,-1)))
            for i,text in enumerate(variants):
                r=check(obj,v,text)
                require(all(bool(n)==(i>=2) for n in r['errors']),'Weak control '+str((obj,v,i)))
                results.append(dict(obj=obj,v=v,case=i,sha=pin(text),**r))
    return results


def grade(rows):
    out=[]
    for t,y in zip(data()['test'],rows,strict=True):
        require(t['id']==y['id'],'Unexpected order')
        obj,v,_=t['id'].split('/')
        text=y['text'].strip()
        out.append(dict(id=t['id'],source=pin(text),**check(obj,int(v),text)))
    return dict(rows=out)


def analysis(series,runs,get,validate):
    from .review import model
    old=series=='different'
    origin='coupled' if old else 'vary'
    train=coupled.training()[0] if old else reorder.intervention()
    parents={r['run'].replace(origin,series):r['result'] for r in get(origin+'.ndjson.gz')}
    require(len(runs)==4 and {r['run'] for r in runs}==set(parents),'Missing fitted arm')
    if validate:
        require(get('different-control.ndjson.gz')[0]==controls(),'Holdout drift')
    results={}
    for r in runs:
        key=r['run']
        x=model(r,{origin+'-fit.json':train,'different-test.json':data()},'module_fit')
        cfg=x['plan']
        require(cfg['adapter']==parents[key]['adapter'] and x['weights']==parents[key]['weights']
                and x['steps']==0 and cfg['max_tokens']==cfg['short_tokens']==1280,'Adapter changed')
        if validate:
            require(grade(x['rows'])==r['grade'],'Scoring drift')
        by=results[key]={}
        pairs=Counter()
        for t,y,g in zip(data()['test'],x['rows'],r['grade']['rows'],strict=True):
            require(t['id']==y['id']==g['id'] and pin(y['text'].strip())==g['source'],'Answer drift')
            obj,v,mode=g['id'].split('/')
            b=by.setdefault(mode,Counter())
            b.update(n=1,passed=g['category']=='pass')
            pairs[mode,obj]+=int(g['category']=='pass')
        for (mode,obj),n in pairs.items():
            by[mode]['both']+=int(n==2)
    return results


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(d/'different-check.json',controls())
        write(d/'different-test.json',data())
    else:
        result=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',result)
        print(d.name,Counter(r['id'].split('/')[-1] for r in result['rows'] if r['category']=='pass'))
