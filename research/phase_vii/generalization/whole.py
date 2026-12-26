"""Generation from specifications, with no reference RTL or edit location in the prompt."""
from random import Random
from collections import Counter
from pathlib import Path
import re
import sys
from .priority_cores import CIRCUITS,stream
from .priority import solution
from .pins import simulate
from .systems import targets,check
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import write,read
from task_families.scan_shadow.verify import ports,policy,design

HEADER='module target(input wire clk,rst,input wire [15:0] d,output wire [15:0] y);'
RULE=('Write the complete synthesizable module. Use this header exactly.\n'+HEADER+
      '\nAt rising clk, synchronous rst clears all state and overrides all events. '
      'Read pre-edge state on the right. Hold unless updated. '
      'Drive y continuously from stored state; unmentioned y bits are zero. No initial, delays, loops, '
      'directives, submodules, system calls or testbench. Output plain Verilog only.\n')

SPECS={
 'dma':('Two unsigned bytes. d[11] loads descriptor from d[7:0]. Return {descriptor,remaining}.',
        ('rearm','d[8] loads remaining from descriptor'),
        ('transfer','d[9] AND d[10] AND remaining nonzero decrements remaining')),
 'mail':('Store d[7:0] on every capture even on a tie. y[8] is valid. y[7:0] is stored data if valid, else zero.',
         ('ack','d[10] clears valid'),('capture','d[8] AND NOT d[9] sets valid')),
 'lock':('Two-bit owner starts at zero. Both requests are ignored unless owner is zero or d[2] is high. '
         'With neither request the owner holds, even with d[2] high. y[1:0] is owner.',
         ('primary','d[0] sets owner to 1'),('secondary','d[1] sets owner to 2')),
 'adc':('Two unsigned nibbles. On d[10], set peak to the max of prior peak and the sample '
        'AFTER this edge, including a new conversion on this same cycle. y[7:0] is {peak,sample}.',
        ('low','d[8] sets sample to d[3:0]'),('high','d[9] sets sample to d[7:4]')),
 'retry':('Unsigned three-bit count. When d[2] is high, latch 2 to the power of the UPDATED count minus one '
          '(mask of that many low ones). y[10:8] is count and y[7:0] is the stored mask.',
          ('failure','d[0] AND count below 7 increments count'),('restart','d[1] clears count')),
 'serializer':('Two unsigned bytes. d[3] captures old shift into snapshot independently. y is {snapshot,shift}.',
          ('advance','d[0] shifts shift left by one and inserts d[2] as LSB'),
          ('inject','d[1] parallel loads shift from d[15:8]'))
}


def prompt(spec,win,order):
    intro,*events=spec
    lines=[f'{label}: {action}.' for label,action in events[::1-2*order]]
    return RULE+intro+'\n'+'\n'.join(lines)+f'\nWhen both events apply, {events[win][0]} wins.'


def synthetic():
    rng=Random(95497)
    for n in range(52):
        a,b,s,h=rng.sample(range(8,16),4)
        x,z=rng.sample('ticket count_q value_q cached shadow payload ptr pointer index_q stored level slot saved data_q'.split(),2)
        e,f=rng.sample('refresh clear_event sample grant expire event_a event_b update load refill shift_in store commit issue'.split(),2)
        rule=n%4
        left=[z,x+'+1',"8'd0",'d[7:0]'][rule]
        right=["8'd0",'d[7:0]',x+'-1',z][rule]
        cond=f'd[{a}]'+(f' && !d[{h}]' if n%3==0 else '')
        desc=(f'Two unsigned bytes. d[{s}] loads {z} from d[7:0]. '
              f'y is {{{z},{x}}}. Arithmetic wraps.',
              (e,f'{cond} sets {x} to {left}'),(f,f'd[{b}] sets {x} to {right}'))
        for win in (0,1):
            choices=[(cond,left),(f'd[{b}]',right)][::1-2*win]
            (p,u),(q,v)=choices
            ans=HEADER+f"""
reg [7:0] {x},{z};
always @(posedge clk)
 if (rst) begin {x}<=0; {z}<=0; end
 else begin
  if (d[{s}]) {z}<=d[7:0];
  if ({p}) {x}<={u};
  else if ({q}) {x}<={v};
 end
assign y={{{z},{x}}};
endmodule"""
            yield n,win,desc,ans,(a,b,s,h,rule,n%3==0)


def expected(seq,params,winner):
    a,b,s,h,rule,gate=params
    v=z=0
    for rst,d in seq:
        if rst:
            v=z=0
        else:
            hit0=d>>a&1 and not (gate and d>>h&1)
            hit1=d>>b&1
            if hit0 and (winner==0 or not hit1):
                v=(z,v+1,0,d%256)[rule]%256
            elif hit1:
                v=(0,d%256,v-1,z)[rule]%256
            if d>>s&1:
                z=d%256
        yield z*256+v


def data():
    train={'ordered':[],'priority':[]}
    test=[]
    pools={}
    for n,win,desc,source,params in synthetic():
        if n<48:
            for k in train:
                order=win if k=='ordered' else (n//4+n)%2
                train[k].append(dict(prompt=prompt(desc,win,order),answer=source,group=n))
        else:
            name=f'generic{n}'
            pools[name]=params
            for order in (0,1):
                test.append(dict(id=f'{name}/{win}/{order}',object=name,group='near',
                          priority=win,order=order,prompt=prompt(desc,win,order)))
    for c in CIRCUITS:
        for win in (0,1):
            for order in (0,1):
                test.append(dict(id=f'{c.name}/{win}/{order}',object=c.name,group='mechanism',
                    priority=win,order=order,prompt=prompt(SPECS[c.name],win,order)))
    for family,c,g,l in targets():
        test.append(dict(id=c.name,object=c.family,group='system',
            prompt=c.spec()+'\nReturn a complete SystemVerilog module without Markdown or explanation.'))
    require(len(set(x['prompt'] for x in test))==len(test)==52,'Duplicate task')
    return train,dict(test=test),pools


def permitted(src):
    if len(src)>16000 or not src.isascii():
        return False
    clean=ports.strip_comments(src)
    if ';' not in clean or ports.compare(clean,HEADER):
        return False
    return policy(design.HEADER+clean.split(';',1)[1]) is None


def admission():
    audit=[]
    seq=list(stream(909))[:528]
    for n,w,desc,src,params in synthetic():
        require(permitted(src),'Rejected label')
        values,_=simulate(src,seq)
        require(values==list(expected(seq,params,w)) and values!=list(expected(seq,params,1-w)),
                'Invalid training rule')
        audit.append(dict(source=pin(src),trace=pin(str(values)),group=n,winner=w))
    require(len(set(x['source'] for x in audit))==len(audit),'Repeated label')
    return audit


def grade(outputs):
    _,corpus,params=data()
    originals={c.family:g for _,c,g,_ in targets()}
    policies={c.name:c for c in CIRCUITS}
    rows=[]
    cache={}
    for t,r in zip(corpus['test'],outputs,strict=True):
        require(t['id']==r['id'],'Stale prediction')
        src=r['text'].strip()
        obj=t['object']
        row=dict(id=t['id'],sha=pin(src),category='invalid',passed=False)
        if t['group']=='system':
            results=[check(originals[obj],src,k) for k in ('terminal','heldout')]
            cls=[x['category'] for x in results]
            row.update(category=cls[0] if cls[0]==cls[1] else 'disagreement',
                 passed=all(x['reward']==1 for x in results),scores=[x['reward'] for x in results])
        elif permitted(src):
            errors=[]
            for seed in (6913,48929):
                seq=list(stream(seed))
                key=pin(src),seed
                if key not in cache:
                    try:
                        cache[key]=simulate(ports.strip_comments(src),seq)[0]
                    except ValueError as exc:
                        if not str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
                            raise
                        cache[key]=None
                if cache[key] is None:
                    row.update(category='compile_or_unknown')
                    break
                err=[]
                for w in [t['priority'],1-t['priority']]:
                    gold=policies[obj].model(seq,not w) if obj in policies else expected(seq,params[obj],w)
                    err.append(sum(v!=y for v,y in zip(cache[key],gold,strict=True)))
                errors.append(err)
            if len(errors)==2:
                good=all(not a for a,b in errors)
                row.update(passed=good,errors=errors,category='pass' if good else
                           'opposite' if all(not b for a,b in errors) else 'other')
        rows.append(row)
    return dict(rows=rows)


if __name__=='__main__':
    p=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,test,_=data()
        write(p/'whole-check.json',admission())
        write(p/'whole-train.json',train)
        write(p/'whole-test.json',test)
    else:
        report=grade(read(p/'result.json')['rows'])
        write(p/'grade.json',report)
        for lo,hi in ((0,16),(16,40),(40,52)):
            print(p.name,lo,Counter(r['category'] for r in report['rows'][lo:hi]))
