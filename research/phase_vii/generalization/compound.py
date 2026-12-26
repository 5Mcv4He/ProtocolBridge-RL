"""Two-site transfer beyond one edit. Single-site and joint faults share one oracle."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
from random import Random
import re
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write
from . import whole,pins,returnrtl,interval

# Two versions change both endpoints. The same double-fault draft cannot answer both.
BLOCKS={
 'capture':('bitpos',('shift_tag',1,4,7),('shift_data',9,15,17),"""
reg [5:0] bitpos;
reg [7:0] tag, payload;
@GATES@
always @(posedge clk) begin
 if (rst) begin bitpos <= 0; tag <= 0; payload <= 0; end
 else if (d[14]) bitpos <= 0;
 else if (d[15]) begin
   bitpos <= bitpos + 1;
   if (shift_tag) tag <= {tag[6:0],d[0]};
   if (shift_data) payload <= {payload[6:0],d[0]};
 end
end
assign y = {tag,payload};"""),
 'admission':('fill',('admit_bulk',1,6,9),('admit_urgent',4,13,15),"""
reg [5:0] fill;
reg [9:0] dropped;
@GATES@
wire pop = d[13] && fill != 0;
wire push = d[15] && (fill == 0 || (d[14] ? admit_urgent : admit_bulk));
always @(posedge clk) begin
 if (rst || d[12]) begin fill <= 0; dropped <= 0; end
 else begin
   fill <= fill + push - pop;
   if (d[15] && !push && dropped != 1023) dropped <= dropped + 1;
 end
end
assign y = {dropped,fill};"""),
 'dispatch':('address',('to_io',6,11,16),('to_ram',25,28,33),"""
wire [5:0] address = d[13:8];
reg [7:0] payload;
reg [1:0] owner;
reg [5:0] completed;
@GATES@
wire retire = (owner == 1 && d[14]) || (owner == 2 && d[7]) || owner == 3;
always @(posedge clk) begin
 if (rst) begin owner <= 0; completed <= 0; payload <= 0; end
 else begin
   if (retire) begin owner <= 0; completed <= completed + 1; end
   if (d[15] && (owner == 0 || retire)) begin
     owner <= to_io ? 1 : (to_ram ? 2 : 3);
     payload <= d[7:0];
   end
 end
end
assign y = {owner,completed,payload};"""),
 'readback':('beat',('sum_enable',12,19,22),('check_enable',29,34,39),"""
reg [5:0] beat;
reg [7:0] sum;
reg error, seen;
@GATES@
always @(posedge clk) begin
 if (rst || d[14]) begin beat <= 0; sum <= 0; error <= 0; seen <= 0; end
 else if (d[15]) begin
   beat <= beat + 1;
   if (sum_enable) sum <= sum + d[7:0];
   if (check_enable) begin
     seen <= 1;
     if (d[7:0] != sum) error <= 1;
   end
 end
end
assign y = {error,seen,beat,sum};""")
}


def source(obj,version,damage=0,alternate=False,offset=(0,0)):
    x,a,b,body=BLOCKS[obj]
    lines=[]
    for i,(name,start,*ends) in enumerate((a,b)):
        hi=ends[version]+offset[i]
        expr=f'{x} >= {start} && {x} <= {hi}'
        if damage & (1<<i):
            expr=f'{x} == {start}'
        elif alternate:
            expr=f'{x} < {hi+1} && {x} >= {start}'
        lines.extend([f'wire {name};',f'assign {name} = {expr};'])
    return whole.HEADER+body.replace('@GATES@','\n'.join(lines))+'\nendmodule'


def stimulus(seed):
    rng=Random(seed)
    # Sticky error logic needs a correct prefix. Exercise the last allowed
    # and first forbidden samples on fresh frames, with an all-zero checksum.
    for stop in (30,34,35,39,40):
        yield 1,0
        for index in range(64):
            yield 0,32768+int(index==stop)
    yield 1,0
    for addr in range(64):
        yield 0,0xc080+addr*256
    yield 1,0
    for index in range(20):
        yield 0,32768+16384*int(index>=5)
    for i in range(2048):
        d=rng.randrange(65536)
        # Uninterrupted frame, priority changes, then arbitrary coincident operations.
        if i%256<96:
            d=32768+((i%64)<<8)+(d%256)
            if i%256 in range(4,32):
                d&=~4096
        elif i%256<168:
            d=(d|32768)&~4096
        else:
            if i%7:
                d&=~16384
            if i%5:
                d&=~4096
        yield int(i%256==0 or i in (197,1427)),d


def predict(obj,v,seq):
    _,a,b,_=BLOCKS[obj]
    va,vb=v if isinstance(v,tuple) else (v,v)
    first=range(a[1],a[2+va]+1)
    second=range(b[1],b[2+vb]+1)
    for rst,d in seq:
        valid=bool(d & 32768)
        flag=bool(d & 16384)
        if rst:
            cursor=left=right=0
        elif obj=='capture':
            if flag:
                cursor=0
            elif valid:
                if cursor in first:
                    left=(2*left+d%2)%256
                if cursor in second:
                    right=(2*right+d%2)%256
                cursor=(cursor+1)%64
        elif obj=='admission':
            if d&4096:
                cursor=left=0
            else:
                delta=-int(cursor>0 and bool(d&8192))
                if valid:
                    if not cursor or cursor in (second if flag else first):
                        delta+=1
                    else:
                        left=min(1023,left+1)
                cursor+=delta
        elif obj=='dispatch':
            if cursor and (flag,bool(d&128),True)[cursor-1]:
                left=(left+1)%64
                cursor=0
            if valid and not cursor:
                addr=d//256%64
                cursor=1 if addr in first else 2 if addr in second else 3
                right=d%256
        elif obj=='readback':
            if flag:
                cursor=left=right=0
            elif valid:
                if cursor in first:
                    right=(right+d)%256
                if cursor in second:
                    left|=1 if right==d%256 else 3
                cursor=(cursor+1)%64
        else:
            raise ValueError(obj)
        yield {'capture':left*256+right,'admission':left*64+cursor,
               'dispatch':(cursor*64+left)*256+right,
               'readback':(left*64+cursor)*256+right}[obj]


def data():
    test=[]
    for obj,(x,a,b,_) in BLOCKS.items():
        for v in (0,1):
            desc='\n'.join(f'{row[0]}: '+interval.requirement(x,row[1],row[2+v],'boundary') for row in (a,b))
            for damage in (0,1,2,3):
                draft=source(obj,v,damage)
                message=(draft+'\n'+desc+'\nReview both assignments. Either, neither or both may only accept '
                         'the first position. Restore the required ranges. Change nothing else. Return the entire module.')
                test.append(dict(id=f'{obj}/{v}/{damage}',starter=pin(draft),prompt=message))
    require(len({t['prompt'] for t in test})==32 and len({t['starter'] for t in test})==28,'Wrong pairing')
    return dict(test=test)


@lru_cache(None)
def trace(text,seed):
    try:
        return pins.simulate(whole.ports.strip_comments(text),list(stimulus(seed)))[0]
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
            raise


@lru_cache(None)
def expected(obj,v,seed):
    return list(predict(obj,v,stimulus(seed)))


def check(obj,v,text):
    if not whole.permitted(text):
        return dict(category='invalid')
    errors=[]
    for seed in (54459,4145):
        got=trace(text,seed)
        if got is None:
            return dict(category='compile_or_unknown')
        errors.append(sum(x!=y for x,y in zip(got,expected(obj,v,seed),strict=True)))
    return dict(category='mismatch' if any(errors) else 'pass',errors=errors)


def controls():
    rows=[]
    forbidden=set()
    for r in returnrtl.synthetic()[0]['mixed']:
        forbidden.add(tuple(map(int,re.search(r'>= (\d+) && \w+ <= (\d+)',r['answer']).groups())))
    for obj,(_,a,b,_) in BLOCKS.items():
        for v in (0,1):
            require(not {(p[1],p[2+v]) for p in [a,b]} & forbidden,'Training repeat')
            for shift in ((-1,0),(1,0),(0,-1),(0,1)):
                text=source(obj,v,offset=shift)
                result=check(obj,v,text)
                require(all(result['errors']),'Hidden endpoint '+str((obj,v,shift)))
                rows.append(dict(obj=obj,v=v,offset=list(shift),source=pin(text),**result))
            for fault in (0,1,2,3,4):
                text=source(obj,v,fault%4,fault==4)
                result=check(obj,v,text)
                require(all(bool(e)==(fault in (1,2,3)) for e in result['errors']),'Hidden failure '+obj)
                rows.append(dict(obj=obj,v=v,fault=fault,source=pin(text),**result))
        for seed in (54459,4145):
            require(expected(obj,0,seed)!=expected(obj,1,seed),'No separation')
    return rows


def grade(answers):
    rows=[]
    for t,y in zip(data()['test'],answers,strict=True):
        require(y['id']==t['id'],'Missing result')
        obj,ver,damage=y['id'].split('/')
        text=y['text'].strip()
        v=int(ver)
        g=check(obj,v,text)
        detail=dict(id=t['id'],source=pin(text),copied=text==source(obj,v,int(damage)),
                    exact=text==source(obj,v))
        if 'errors' in g:
            # Behavior consistent with a particular partial repair is evidence
            # about the file, not a claim about the model's decision process.
            detail['matches']=[z for z in range(4) if all(
                trace(text,k)==trace(source(obj,v,z),k) for k in (54459,4145))]
            detail['other']=all(trace(text,k)==expected(obj,1-v,k) for k in (54459,4145))
        rows.append(dict(**detail,**g))
    return dict(rows=rows)


def analysis(runs,get,validate,series='compound'):
    from .review import model
    control,=get('compound-control.ndjson.gz')
    if validate:
        require(controls()==control,'Admissibility drift')
    if series=='compound':
        parents={r['run'].replace('returnrtl',series):r['result'] for r in get('returnrtl.ndjson.gz')}
        fit=returnrtl.synthetic()[0]
        names=set(parents)
    else:
        from . import coupled
        parents={}
        fit,checks=coupled.training(validate)
        names={f'{series}-{seed}-{arm}' for seed in [712,942] for arm in fit}
        if validate:
            require(checks==get('coupled-control.ndjson.gz')[0],'New fit drift')
    require(len(runs)==len(names) and {r['run'] for r in runs}==names,'Incomplete compound study')
    out={}
    for run in runs:
        key=run['run']
        train='returnrtl' if parents else series
        x=model(run,{train+'-fit.json':fit,'compound-test.json':data()},'module_fit')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['max_tokens']==cfg['short_tokens']==1280,'Limits changed')
        if parents:
            require(x['weights']==parents[key]['weights'] and cfg.get('adapter')==parents[key].get('adapter')
                    and cfg['arm']=='base','Different fitted model')
        else:
            require('start' not in cfg and cfg['lr']==5e-5 and key==f"coupled-{cfg['seed']}-{cfg['arm']}",
                    'Changed fit')
        if validate:
            require(grade(x['rows'])==run['grade'],'Changed grade')
        by=out[key]={}
        pairs=Counter()
        for t,y,g in zip(data()['test'],x['rows'],run['grade']['rows'],strict=True):
            require(t['id']==g['id']==y['id'] and g['source']==pin(y['text'].strip()),'Response drift')
            obj,v,damage=t['id'].split('/')
            b=by.setdefault(damage,Counter())
            success=g['category']=='pass'
            b.update(n=1,success=success,exact=g['exact'],copy=g['copied'],length=y['stop']=='length',
                     partial=damage=='3' and g.get('matches') in [[1],[2]],
                     regression=damage in ('1','2') and g.get('matches')==[3],
                     opposite=g.get('other',False))
            b[g['category']]+=1
            pairs[damage,obj]+=int(success)
        for (d,obj),n in pairs.items():
            by[d]['both']+=int(n==2)
    return out


if __name__=='__main__':
    dest=Path(sys.argv[1])
    out=grade(read(dest/'result.json')['rows'])
    write(dest/'grade.json',out)
    print(dest.name,Counter(r['id'][-1] for r in out['rows'] if r['category']=='pass'))
