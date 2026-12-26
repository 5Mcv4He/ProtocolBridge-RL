"""Four independent subsystem specifications never used for tuning wiring models."""
from collections import Counter
from random import Random
from pathlib import Path
import sys
from . import whole,pins,wiring
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write

# Positive and negative internal enable conventions are externally equivalent.
DEVICES={
 'baud':('advance','On advance, add d[7:0] to the fractional divider. Count overflows. '
         'd[8] restarts both counters with priority.',
"""reg [7:0] wraps, fraction;
always @(posedge clk) begin
 if (rst || d[8]) begin wraps <= 0; fraction <= 0; end
 else if (ENABLE) begin
   fraction <= fraction + d[7:0];
   if ({1'b0,fraction} + {1'b0,d[7:0]} >= 256) wraps <= wraps + 1;
 end
end
assign y = {wraps,fraction};"""),
 'ramp':('update','When update is asserted, move the output toward unsigned d[7:0] by at most '
         'the step size. d[8] configures the step from d[11:9] for later cycles.',
"""reg [7:0] value;
reg [2:0] step;
always @(posedge clk) begin
 if (rst) begin step <= 1; value <= 0; end
 else begin
   if (d[8]) step <= d[11:9];
   if (ENABLE) begin
     if (d[7:0] > value) value <= (d[7:0] - value <= step) ? d[7:0] : value + step;
     else value <= (value - d[7:0] <= step) ? d[7:0] : value - step;
   end
 end
end
assign y = {5'b0,step,value};"""),
 'deglitch':('sample','A channel accepts a change only if three successive samples agree. '
              'Latch change flag until d[8] clears it. A simultaneous change wins.',
"""reg [1:0] votes;
reg level, changed;
always @(posedge clk) begin
 if (rst) begin votes <= 0; level <= 0; changed <= 0; end
 else begin
   if (d[8]) changed <= 0;
   if (ENABLE) begin
     if (d[0] == level) votes <= 0;
     else if (votes == 2) begin votes <= 0; level <= d[0]; changed <= 1; end
     else votes <= votes + 1;
   end
 end
end
assign y = {12'b0,changed,level,votes};"""),
 'gearbox':('accept','Pack four accepted nibbles MSB first. Hold the last published word. '
            'A d[8] flush cancels partial work and blocks a simultaneous accept.',
"""reg [11:0] residue;
reg [15:0] published;
reg [1:0] phase;
always @(posedge clk) begin
 if (rst) begin published <= 0; phase <= 0; residue <= 0; end
 else if (d[8]) phase <= 0;
 else if (ENABLE) begin
   residue <= {residue[7:0],d[3:0]};
   phase <= phase + 1;
   if (phase == 3) published <= {residue,d[3:0]};
 end
end
assign y = published;""")
}


def body(obj,internal_negative,low):
    pin_name,_,template=DEVICES[obj]
    control='inhibit' if internal_negative else 'perform'
    operator='!' if low!=internal_negative else ''
    src=whole.HEADER+f'\nwire {pin_name} = d[15];\nwire {control} = {operator}{pin_name};\n'
    return src+template.replace('ENABLE','!inhibit' if internal_negative else 'perform')+'\nendmodule'


def stimulus(seed):
    rng=Random(seed)
    # Dense runs with occasional stalls, cancellations, reset and same-edge events.
    for i in range(4096):
        d=rng.randrange(65536)
        if rng.randrange(4):
            d &= ~(1<<8)
        yield int(i%197==0),d


def oracle(obj,seq,low):
    for rst,d in seq:
        enabled=bool(d>>15)!=low
        extra=bool(d&256)
        if rst:
            total=value=last=flag=published=0
            step=1
            waiting=[]
        elif obj=='baud':
            if extra:
                total=0
            elif enabled:
                total=(total+d%256)%65536
        elif obj=='ramp':
            if enabled:
                value=max(value-step,min(value+step,d%256))
            if extra:
                step=(d>>9)%8
        elif obj=='deglitch':
            if extra:
                flag=0
            if enabled:
                waiting=waiting+[d%2] if d%2!=last else []
                if len(waiting)==3:
                    flag,last,waiting=1,waiting.pop(),[]
        elif obj=='gearbox':
            if extra:
                waiting=[]
            elif enabled:
                waiting.append(d%16)
                if len(waiting)==4:
                    published=sum(x*16**j for j,x in enumerate(reversed(waiting)))
                    waiting=[]
        else:
            raise ValueError(obj)
        yield {'baud':total,'ramp':step*256+value,'deglitch':flag*8+last*4+len(waiting),
               'gearbox':published}[obj]


def data():
    rows=[]
    for obj,(signal,note,_) in DEVICES.items():
        for inv in (0,1):
            for start in (0,1):
                src=body(obj,inv,start)
                for desired in (0,1):
                    p=wiring.message(src,signal,not desired)
                    rows.append(dict(id=f'{obj}/{inv}/{start}/{desired}',object=obj,inv=inv,
                           start=start,desired=desired,prompt=p+'\nFunction to preserve: '+note))
    require(len(rows)==len({r['prompt'] for r in rows})==32,'Ambiguous test')
    return dict(test=rows)


def grade(answers):
    cache={}
    rows=[]
    for t,y in zip(data()['test'],answers,strict=True):
        require(y['id']==t['id'],'Identity drift')
        src=y['text'].strip()
        obj=t['object']
        result=dict(id=t['id'],source=pin(src),passed=False,category='invalid',
                same=src==body(obj,t['inv'],t['start']),exact=src==body(obj,t['inv'],t['desired']))
        if whole.permitted(src):
            for seed in (8361,72):
                key=pin(src),seed
                seq=list(stimulus(seed))
                if key not in cache:
                    try:
                        cache[key]=pins.simulate(whole.ports.strip_comments(src),seq)[0]
                    except ValueError as exc:
                        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
                            raise
                        cache[key]=None
                trace=cache[key]
                if trace is None:
                    result.update(category='compile_or_unknown')
                    break
                expected=list(oracle(obj,seq,t['desired']))
                failures=sum(u!=v for u,v in zip(trace,expected,strict=True))
                result.setdefault('checks',[]).append(dict(seed=seed,bad=failures,trace=pin(str(trace))))
            else:
                ok=not any(r['bad'] for r in result['checks'])
                result.update(passed=ok,category='pass' if ok else 'mismatch')
        rows.append(result)
    return dict(rows=rows)


def controls():
    docs=[dict(id=t['id'],text=body(t['object'],t['inv'],t['start'])) for t in data()['test']]
    records=grade(docs)['rows']
    require(all(s['passed']==s['exact'] and len(s['checks'])==2 and
                all(bool(r['bad'])!=s['exact'] for r in s['checks']) for s in records),'Weak holdout')
    return records


def analysis(runs,panel,previous,train,validate):
    from .review import model
    p={v['run'].replace('wiring','holdpins'):v for v in previous}
    if validate:
        require(controls()==panel,'Gate drift')
    require(len(runs)==len(p)==7 and set(p)=={r['run'] for r in runs},'Panel identity')
    out={}
    for r in runs:
        v=model(r,{'wiring-fit.json':train,'holdpins-test.json':data()},'module_fit')
        parent=p[r['run']]
        cfg=v['plan']
        require(v['steps']==0 and cfg['arm']=='base' and cfg['max_tokens']==cfg['short_tokens']==1280
                and cfg.get('adapter')==parent['result'].get('adapter') and v['weights']==parent['result']['weights']
                and cfg.get('start')==(parent['run'] if 'adapter' in parent['result'] else None),'Changed adapter')
        if validate:
            require(grade(v['rows'])==r['grade'],'Holdout grade drift')
        b=Counter()
        objects=Counter()
        pairs={}
        for t,y,g in zip(data()['test'],v['rows'],r['grade']['rows'],strict=True):
            require(t['id']==y['id']==g['id'] and pin(y['text'].strip())==g['source'],'Changed answer')
            b.update(n=1,success=g['passed'],copy=g['same'],exact=g['exact'])
            b['negative' if t['inv'] else 'positive']+=g['passed']
            b['kept' if t['desired']==t['start'] else 'fixed']+=g['passed']
            pairs.setdefault(t['id'][:-1],[]).append(g['passed'])
            objects[t['object']]+=g['passed']
        b.update(both=sum(all(v) for v in pairs.values()),all_eight=sum(v==8 for v in objects.values()))
        out[r['run']]=dict(b)
    return out


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(d/'holdpins-check.json',controls())
        write(d/'holdpins-test.json',data())
    else:
        doc=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',doc)
        print(d.name,sum(r['passed'] for r in doc['rows']))
