"""Occlusion-free transfer: every requested endpoint must affect visible behavior."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
from random import Random
import re
import sys
from . import interval,returnrtl,whole,pins,literals,bounds
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write

# Synchronous research subsystems. A frame consists of 64 accepted slots.
OBJECTS={
 'serial':('bitno','take_bit',3,(8,12),'shift sampled data bits into a receive word',
 """reg [15:0] history;
always @(posedge clk) begin
 if (rst) begin bitno <= 0; history <= 0; end
 else if (d[13]) bitno <= 0;
 else if (d[14]) begin
   bitno <= bitno + 1;
   if (take_bit) history <= {history[14:0],d[0]};
 end
end
assign y = history;"""),
 'reservation':('frame_slot','owns_link',7,(8,10),'give the waiting client access to its reserved link',
 """reg waiting, sent;
reg [13:0] grants;
wire issue_now = d[14] && owns_link && waiting;
always @(posedge clk) begin
 if (rst) begin frame_slot <= 0; waiting <= 0; grants <= 0; sent <= 0; end
 else begin
   if (d[14]) frame_slot <= frame_slot + 1;
   waiting <= d[13] || (waiting && !issue_now);
   sent <= issue_now;
   if (issue_now) grants <= grants + 1;
 end
end
assign y = {grants, waiting, sent};"""),
 'inspection':('column','inspect',16,(12,18),'inspect the active image columns for a threshold crossing',
 """reg [7:0] threshold;
reg [6:0] defects;
reg sticky;
always @(posedge clk) begin
 if (rst) begin column <= 0; threshold <= 128; defects <= 0; sticky <= 0; end
 else begin
   if (d[13]) threshold <= d[7:0];
   if (d[12]) sticky <= 0;
   if (d[14]) begin
     column <= column + 1;
     if (inspect && d[7:0] > threshold) begin
       sticky <= 1;
       if (defects != 127) defects <= defects + 1;
     end
   end
 end
end
assign y = {sticky, defects, threshold};"""),
 'lane':('beat','load_word',24,(16,20),'assemble the current transfer into alternating byte lanes',
 """reg [15:0] staging, published;
always @(posedge clk) begin
 if (rst) begin beat <= 0; staging <= 0; published <= 0; end
 else if (d[14]) begin
   beat <= beat + 1;
   if (load_word) begin
     if (beat[0]) staging[15:8] <= d[7:0];
     else staging[7:0] <= d[7:0];
   end
   if (beat == 63) published <= staging;
 end
end
assign y = published;""")
}


def source(obj,line):
    x,w,*_,body=OBJECTS[obj]
    return f'{whole.HEADER}\nreg [5:0] {x};\nwire {w};\n{line}\n{body}\nendmodule'


def stream(seed):
    rng=Random(seed)
    for i in range(2048):
        d=rng.randrange(1<<15)
        if i%257<67:
            d=0x4000 | (i*39+41)%256
        elif rng.randrange(8):
            d &= ~(1<<13)
        yield int(i%257==0),d


def oracle(obj,n,seq):
    lo=OBJECTS[obj][2]
    valid=set(range(lo,lo+n))
    for reset,d in seq:
        data=d%256
        clk_en=bool(d & 16384)
        aux=bool(d & 8192)
        if reset:
            slot=state=wait=grants=errors=latched=0
            pair=[0,0]
            threshold=128
        elif obj=='reservation':
            issued=clk_en and slot in valid and wait
            grants=(grants+issued)%16384
            wait=aux or (wait and not issued)
            state=grants*4+wait*2+issued
            slot=(slot+clk_en)%64
        elif obj=='serial':
            if aux:
                slot=0
            elif clk_en:
                if slot in valid:
                    state=(2*state+d%2)%65536
                slot=(slot+1)%64
        elif obj=='inspection':
            fault=clk_en and slot in valid and data>threshold
            if aux:
                threshold=data
            errors=min(errors+fault,127)
            latched=fault or (latched and not d&4096)
            slot=(slot+clk_en)%64
        elif obj=='lane' and clk_en:
            if slot in valid:
                pair[slot%2]=data
            slot=(slot+1)%64
            if slot==0:
                state=int.from_bytes(bytes(pair),'little')
        yield (latched*32768+errors*256+threshold) if obj=='inspection' else state


def description(obj,n,kind):
    x,_,lo,_,intent,_=OBJECTS[obj]
    if kind=='manual':
        return (f'The device must {intent}. Use {x} starting at {lo}. '
                f'At position {lo+n} the next field begins and this action must already be off.')
    return interval.requirement(x,lo,lo+n-1,kind)


def data(full):
    items=[]
    for obj,(x,w,lo,sizes,*_) in OBJECTS.items():
        draft=source(obj,f'assign {w} = {x} == {lo};')
        for n in sizes:
            for kind in ('inclusive','boundary','manual','count'):
                desc=description(obj,n,kind)
                prompt=(returnrtl.prompt(draft,desc,w) if full else interval.request(x,w,lo,draft+'\n'+desc))
                items.append(dict(id=f'{obj}/{n}/{kind}',prompt=prompt))
    require(len({r['prompt'] for r in items})==len(items)==32,'Duplicated input')
    return dict(test=items)


def check(obj,n,src):
    if not whole.permitted(src):
        return dict(category='invalid')
    checks=[]
    for seed in (968,7312):
        seq=list(stream(seed))
        expected=list(oracle(obj,n,seq))
        try:
            observed,_=pins.simulate(whole.ports.strip_comments(src),seq)
        except ValueError as exc:
            if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
                raise
            return dict(category='compile_or_unknown')
        diff=[i for i,(a,b) in enumerate(zip(observed,expected,strict=True)) if a!=b]
        checks.append(dict(seed=seed,trace=pin(str(observed)),correct=pin(str(expected)),n=len(diff),
                      first=min(diff,default=None)))
    return dict(category='mismatch' if any(r['n'] for r in checks) else 'pass',checks=checks)


def controls():
    seen={tuple(v['bounds']) for v in interval.train()['mixed']}
    for r in returnrtl.synthetic()[0]['mixed']:
        pair,=re.findall(r'>= (\d+) && \w+ <= (\d+)',r['answer'])
        seen.add(tuple(map(int,pair)))
    seen.update((a,b) for _,a,b in interval.CASES)
    seen.update((r[4],r[5]) for r in bounds.RULES)
    records=[]
    for obj,(x,w,lo,sizes,*_) in OBJECTS.items():
        for n in sizes:
            require((lo,lo+n-1) not in seen,'Repeated endpoints')
            for delta in (0,-1,1,1-n):
                line=interval.solution(x,w,lo,lo+n-1+delta)
                src=source(obj,line)
                r=check(obj,n,src)
                require(r['category']==('pass' if not delta else 'mismatch') and
                        all(bool(v['n'])==bool(delta) for v in r['checks']),'Occluded endpoint')
                records.append(dict(object=obj,width=n,delta=delta,code=pin(src),**r))
    return records


def grade(rows,full):
    result=[]
    check_once=lru_cache(None)(check)
    for y,t in zip(rows,data(full)['test'],strict=True):
        require(t['id']==y['id'],'Wrong test')
        obj,num,_=t['id'].split('/')
        n=int(num)
        x,w,lo,*_=OBJECTS[obj]
        text=y['text'].strip()
        doc=dict(id=t['id'],response=pin(text),passed=False,category='syntax')
        if full or literals.accept(text,x,w):
            src=text if full else source(obj,text)
            actual=check_once(obj,n,src)
            fixed=interval.solution(x,w,lo,lo+n-1)
            doc.update(actual,source=pin(src),passed=actual['category']=='pass',
                       exact=src==source(obj,fixed),same=src==source(obj,f'assign {w} = {x} == {lo};'))
        result.append(doc)
    return dict(rows=result)


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(d/'applied-check.json',controls())
        for k in ('applied','appliedfull'):
            write(d/(k+'-test.json'),data(k=='appliedfull'))
    else:
        doc=grade(read(d/'result.json')['rows'],d.name.startswith('appliedfull'))
        write(d/'grade.json',doc)
        print(d.name,Counter(r['id'].split('/')[-1] for r in doc['rows'] if r['passed']))


def analysis(runs,control,parents,full,validate):
    from .review import model,paired_difference
    name,source_set=('appliedfull','returnrtl') if full else ('applied','interval')
    inputs={source_set+'-fit.json':returnrtl.synthetic()[0] if full else interval.train(),
            name+'-test.json':data(full)}
    base={r['run'].replace(source_set,name):r for r in parents}
    require(len(runs)==len(base) and set(base)=={r['run'] for r in runs},'Missing transfer')
    require(not validate or controls()==control,'Gate drift')
    by={}
    scores={}
    for r in runs:
        k=r['run']
        x=model(r,inputs,'module_fit' if full else 'sft')
        prev=base[k]
        parent=prev['result']
        cfg=x['plan']
        require(cfg.get('adapter')==parent.get('adapter') and x['weights']==parent['weights']
                and cfg['max_tokens']==parent['plan']['max_tokens'] and cfg['arm']=='base' and
                cfg.get('short_tokens')==parent['plan'].get('short_tokens')
                and cfg.get('start')==(prev['run'] if 'adapter' in parent else None) and
                not x['steps'],'Transfer mismatch')
        if validate:
            require(grade(x['rows'],full)==r['grade'],'Changed verdict')
        by[k]={}
        pairs={}
        scores[k]={}
        for t,y,g in zip(data(full)['test'],x['rows'],r['grade']['rows'],strict=True):
            require(t['id']==y['id']==g['id'] and g['response']==pin(y['text'].strip()),'Changed file')
            obj,n,role=t['id'].split('/')
            b=by[k].setdefault(role,Counter())
            b.update(n=1,success=g['passed'],exact=g.get('exact',False),copied=g.get('same',False))
            b[g['category']]+=1
            pairs.setdefault((role,obj),[]).append(g['passed'])
            scores[k].setdefault(role,[]).append(g['passed'])
        for (role,obj),values in pairs.items():
            by[k][role]['both']+=int(all(values))
    effect={}
    for seed in (712,942):
        a,b=[scores[f'{name}-{seed}-{arm}'] for arm in ('explicit','mixed')]
        effect[str(seed)]={role:paired_difference([dict(group=t['id'].split('/')[0])
             for t in data(full)['test'] if t['id'].endswith('/'+role)],a[role],b[role]) for role in a}
    return dict(arms=by,paired=effect)
