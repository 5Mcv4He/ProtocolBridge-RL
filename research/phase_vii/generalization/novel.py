"""Post-design holdout for the same frozen RTL adapters. Oracle state uses event history."""
from collections import Counter
from dataclasses import dataclass
from random import Random
from pathlib import Path
import sys
from . import whole,pins
from research.phase_vi.pipeline import read,write
from research.phase_vi.assets import require,pin


@dataclass(frozen=True)
class Device:
    intro: str
    policies: tuple
    regs: str
    state: str
    logic: tuple

    def body(self,expr):
        return whole.HEADER+'\n'+self.regs+'\n'+self.state.replace('POLICY',expr)+'\nendmodule'

    def prompt(self,k,mode):
        guidance={'bare':'','declarations':'\nSuggested storage:\n'+self.regs,
                  'frame':'\nOptional partial RTL. Fill the missing expression and return the whole module:\n'+
                         self.body('/* missing */')}[mode]
        return whole.RULE+self.intro+' '+self.policies[k]+guidance


DEVICES={
 'pair_accum':Device(
    'Add pairs of enabled samples. When d[8] is high, d[7:0] is an unsigned sample. '
    'Store the first, then on the next enabled edge output the sum in y[7:0] and restart pairing. '
    'Only completed pairs change the output. d[9] discards a partial pair and suppresses sampling.',
    ('Clip the sum at 255.','The sum wraps modulo 256.'),
    'reg pending; reg [7:0] first_q,sum_q;',
    """wire [8:0] total = {1'b0,first_q} + {1'b0,d[7:0]};
always @(posedge clk)
 if (rst) begin first_q<=0; pending<=0; sum_q<=0; end
 else if (d[9]) pending<=0;
 else if (d[8]) begin
  pending<=!pending;
  if (!pending) first_q<=d[7:0];
  else sum_q<=POLICY;
 end
assign y = {8'b0,sum_q};""",
    ("total[8] ? 8'hff : total[7:0]",'total[7:0]')),
 'pulse_span':Device(
    'Measure the length of each uninterrupted high run of d[0]. On the first low after a run, '
    'record the length in y[7:0]. Additional low samples hold the measurement.',
    ('Count every high edge, saturating at 255.','Count every high edge, wrapping modulo 256.'),
    'reg in_run; reg [7:0] count_q,last_q;',
    """always @(posedge clk)
 if (rst) begin in_run<=0; count_q<=0; last_q<=0; end
 else begin
  in_run<=d[0];
  if (d[0]) count_q<=POLICY;
  else begin
   if (in_run) last_q<=count_q;
   count_q<=0;
  end
 end
assign y={8'd0,last_q};""",
    ("(&count_q) ? count_q : count_q+8'd1","count_q+8'd1")),
 'capture_bank':Device(
    'Two bytes in independent storage. d[8] writes d[7:0] to bank d[9]. '
    'd[10] requests reading bank d[11]. The read value appears in y[7:0] immediately after '
    'the request edge and remains until the next read. Writes always occur even with a read.',
    ('A simultaneous write and read of the same bank returns the old byte.',
     'A simultaneous write and read of the same bank returns the new byte.'),
    'reg [7:0] b0,b1,rd;',
    """wire [7:0] stored = d[11] ? b1 : b0;
always @(posedge clk)
 if (rst) begin b0<=0; b1<=0; rd<=0; end
 else begin
  if (d[8] && !d[9]) b0<=d[7:0];
  if (d[8] && d[9]) b1<=d[7:0];
  if (d[10]) rd<=POLICY;
 end
assign y={8'd0,rd};""",
    ('stored','(d[8] && (d[11]==d[9])) ? d[7:0] : stored')),
 'frame_digest':Device(
    'Track unsigned valid bytes. Valid is d[8], byte is d[7:0]. On d[9], finish the frame, '
    'record the digest in y[7:0] including a valid byte on this edge, and begin fresh next edge. '
    'Only end of frame changes the output. Empty digest is zero.',
    ('Use the bitwise XOR of the bytes.','Use the sum of the bytes modulo 256.'),
    'reg [7:0] partial_q,digest_q;',
    """wire [7:0] term = d[8] ? d[7:0] : 0;
wire [7:0] updated = POLICY;
always @(posedge clk)
 if (rst) begin partial_q<=0; digest_q<=0; end
 else if (d[9]) begin digest_q<=updated; partial_q<=0; end
 else partial_q<=updated;
assign y={8'd0,digest_q};""",
    ('partial_q ^ term','partial_q + term'))
}


def stimulus(seed):
    rng=Random(seed)
    yield 1,0
    for span in [1,2,254,255,256,257,511,512]:
        yield 1,65535
        for _ in range(span):
            yield 0,rng.randrange(65536)|1
        yield 0,0
        yield 0,0
    for i in range(2048):
        yield int(i%97==0),rng.randrange(65536)


def oracle(name,seq,variant):
    from functools import reduce
    from operator import xor
    pending=[]
    bank=[0,0]
    value=0
    for rst,d in seq:
        v=d%256
        if rst:
            pending.clear()
            bank=[0,0]
            value=0
        elif name=='pair_accum':
            if d&512:
                pending.clear()
            elif d&256:
                pending.append(v)
                if len(pending)==2:
                    value=sum(pending)%256 if variant else min(sum(pending),255)
                    pending.clear()
        elif name=='pulse_span':
            if d%2:
                pending.append(1)
            elif pending:
                value=len(pending)%256 if variant else min(len(pending),255)
                pending.clear()
        elif name=='capture_bank':
            old=bank.copy()
            if d&256:
                bank[(d>>9)%2]=v
            if d&1024:
                value=(bank if variant else old)[(d>>11)%2]
        elif name=='frame_digest':
            if d&256:
                pending.append(v)
            if d&512:
                value=sum(pending)%256 if variant else reduce(xor,pending,0)
                pending.clear()
        else:
            raise ValueError(name)
        yield value


def data():
    rows=[]
    for name,d in DEVICES.items():
        for mode in ('bare','declarations','frame'):
            for k in (0,1):
                rows.append(dict(id=f'{name}/{mode}/{k}',object=name,variant=k,mode=mode,
                                  prompt=d.prompt(k,mode)))
    require(len({r['prompt'] for r in rows})==len(rows),'Duplicated claim')
    return dict(test=rows)


def controls():
    logs=[]
    for name,d in DEVICES.items():
        for seed in [6827,65353]:
            seq=list(stimulus(seed))
            gold=[list(oracle(name,seq,k)) for k in (0,1)]
            for k in (0,1):
                src=d.body(d.logic[k])
                require(whole.permitted(src),'Reference not admitted')
                trace,_=pins.simulate(src,seq)
                require(trace==gold[k] and trace!=gold[1-k],'No witness '+name)
                diff=[i for i,(a,b) in enumerate(zip(*gold,strict=True)) if a!=b]
                logs.append(dict(seed=seed,object=name,variant=k,source=pin(src),trace=pin(str(trace)),
                                 edges=len(trace),witnesses=len(diff),first=diff[0]))
    return logs


def grade(outputs):
    cache={}
    outcomes=[]
    for t,out in zip(data()['test'],outputs,strict=True):
        require(t['id']==out['id'],'Wrong generation')
        src=out['text'].strip()
        r=dict(id=t['id'],sha=pin(src),category='invalid',passed=False)
        if whole.permitted(src):
            errors=[]
            for seed in [6827,65353]:
                seq=list(stimulus(seed))
                key=src,seed
                if key not in cache:
                    try:
                        cache[key]=pins.simulate(whole.ports.strip_comments(src),seq)[0]
                    except ValueError as exc:
                        if str(exc).startswith(('Trusted core failed to compile','Incomplete or unknown')):
                            cache[key]=None
                        else:
                            raise
                if cache[key] is None:
                    r['category']='compile_or_unknown'
                    break
                errors.append([sum(x!=y for x,y in zip(cache[key],oracle(t['object'],seq,k),strict=True))
                               for k in (t['variant'],1-t['variant'])])
            if len(errors)==2:
                ok=all(x==0 for x,y in errors)
                r.update(errors=errors,passed=ok,category='pass' if ok else
                         'opposite' if all(y==0 for x,y in errors) else 'other')
        outcomes.append(r)
    return dict(rows=outcomes)


if __name__=='__main__':
    p=Path(sys.argv[1])
    if len(sys.argv)>2:
        checks=controls()
        write(p/'novel-test.json',data())
        write(p/'novel-check.json',checks)
        print(len(checks),Counter((r['object'],r['witnesses']) for r in checks))
    else:
        result=grade(read(p/'result.json')['rows'])
        write(p/'grade.json',result)
        print(p.name,Counter((r['id'].split('/')[1],r['category']) for r in result['rows']))
