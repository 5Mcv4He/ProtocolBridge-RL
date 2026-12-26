"""Held-out whole-module exercise controlling only trigger rendering at test."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import sys
from . import whole
from .priority_cores import stream
from .pins import simulate
from research.phase_vi.pipeline import write,read
from research.phase_vi.assets import pin,require


@dataclass(frozen=True)
class Example:
    description: str
    events: tuple
    decl: str
    reset: str
    additional: str
    output: str

    def rtl(self,winner):
        a,b=self.events[::1-2*winner]
        return whole.HEADER+f"""
{self.decl}
always @(posedge clk) begin
 if (rst) begin {self.reset} end
 else begin
  {self.additional}
  if ({a[2]}) {a[4]};
  else if ({b[2]}) {b[4]};
 end
end
assign y={self.output};
endmodule"""


HELD={
 'doorbell':Example('Unsigned bytes shadow and ticket. d[12] captures d[7:0] in shadow, independently. '
    'Return {shadow,ticket}.',
    [('ring','d[9] AND d[10]','d[9] && d[10]','loads ticket from shadow','ticket<=shadow'),
     ('retire','d[11] AND NOT d[13]','d[11] && !d[13]','clears ticket','ticket<=0')],
    'reg [7:0] shadow,ticket;','ticket<=0; shadow<=0;','if (d[12]) shadow<=d[7:0];','{shadow,ticket}'),
 'credits':Example('Unsigned 4-bit count. Drive y[3:0] with count.',
    [('refund','d[4] AND count below 15','d[4] && count<15','increments count','count<=count+1'),
     ('consume','d[5] AND count nonzero','d[5] && count!=0','decrements count','count<=count-1')],
    'reg [3:0] count;','count<=0;','','{12\'d0,count}'),
 'countdown':Example('Unsigned bytes timer and snapshot. d[14] captures the old timer into snapshot independently. '
    'Return {snapshot,timer}.',
    [('expire','d[9] AND timer nonzero','d[9] && timer!=0','decrements timer','timer<=timer-1'),
     ('program_timer','d[10] AND NOT d[8]','d[10] && !d[8]','loads timer from d[7:0]','timer<=d[7:0]')],
    'reg [7:0] timer,snapshot;','timer<=0; snapshot<=0;','if(d[14]) snapshot<=timer;','{snapshot,timer}'),
 'sticky':Example('One 8-bit sticky status register named flags, driven to y[7:0].',
    [('raise_bits','d[8] AND NOT d[9]','d[8] && !d[9]','sets flags to flags bitwise OR d[7:0]','flags<=flags|d[7:0]'),
     ('acknowledge','d[10] AND d[11]','d[10] && d[11]','clears only bits of flags selected by d[7:0]','flags<=flags&~d[7:0]')],
    'reg [7:0] flags;','flags<=0;','','{8\'d0,flags}'),
 'retry_data':Example('Unsigned bytes current and backup. d[15] saves the old current to backup, independently. Return {current,backup}.',
    [('send','d[14] AND NOT d[11]','d[14] && !d[11]','loads current from d[7:0]','current<=d[7:0]'),
     ('replay','d[9] AND d[10]','d[9] && d[10]','restores current from backup','current<=backup')],
    'reg [7:0] current,backup;','current<=0; backup<=0;','if(d[15]) backup<=current;','{current,backup}'),
 'trace_byte':Example('One 8-bit scan register named bits. Drive y[7:0] with bits.',
    [('serial','d[8] AND d[9]','d[8] && d[9]','shifts bits right once inserting d[7] into bit 7','bits<={d[7],bits[7:1]}'),
     ('erase','d[11] AND NOT d[12]','d[11] && !d[12]','clears bits','bits<=0')],
    'reg [7:0] bits;','bits<=0;','','{8\'d0,bits}'),
}


def oracle(name,seq,win):
    # Compute competing state proposals from a snapshot before arbitration.
    x=z=0
    for rst,d in seq:
        b=d%256
        old=x
        if name=='doorbell':
            opts=[(d&1536==1536,z),(d&10240==2048,0)]
            if d&4096:
                z=b
        elif name=='credits':
            opts=[(d&16 and x<15,x+1),(d&32 and x,x-1)]
        elif name=='countdown':
            opts=[(d&512 and x,x-1),(d&1280==1024,b)]
            if d&16384:
                z=x
        elif name=='sticky':
            opts=[(d&768==256,x|b),(d&3072==3072,x&~b)]
        elif name=='retry_data':
            opts=[(d&18432==16384,b),(d&1536==1536,z)]
            if d&32768:
                z=x
        elif name=='trace_byte':
            opts=[(d&768==768,(x//2)+(b&128)),(d&6144==2048,0)]
        else:
            raise ValueError(name)
        x=next((v for hit,v in opts[::1-2*win] if hit),old)
        if rst:
            x=z=0
        yield x*256+z if name=='retry_data' else z*256+x


def data():
    train=whole.data()[0]['priority']
    augmented=[]
    for v in train:
        s=v['prompt']
        # Vary encoding but neither the label nor priority. No new elementary
        # operation or new state structure appears in these 96 targets.
        if v['group']%2==0:
            s=s.replace(' && !',' AND NOT ')
        if v['group']%3!=2:
            s=s.replace(' sets ',' loads ').replace(' to ',' from ')
        augmented.append(dict(v,prompt=s))
    tests=[]
    for name,spec in HELD.items():
        for mode in ('prose','trigger'):
            desc=(spec.description,*[(event,(natural if mode=='prose' else rtl)+' '+action)
                      for event,natural,rtl,action,line in spec.events])
            for w in [0,1]:
                for order in [0,1]:
                    tests.append(dict(id=f'{name}/{mode}/{w}/{order}',object=name,mode=mode,win=w,order=order,
                                      prompt=whole.prompt(desc,w,order)))
    return dict(language=augmented),dict(test=tests)


def qualify():
    checks=[]
    for name,c in HELD.items():
        for seed in (821,73139):
            seq=list(stream(seed))
            expected=[list(oracle(name,seq,w)) for w in (0,1)]
            for win in [0,1]:
                src=c.rtl(win)
                require(whole.permitted(src),'Reference incompatible')
                actual,_=simulate(src,seq)
                require(actual==expected[win] and actual!=expected[1-win],name)
                checks.append(dict(name=name,seed=seed,win=win,source=pin(src),trace=pin(str(actual)),
                   opposite=sum(a!=b for a,b in zip(*expected))))
    return checks


def grade(output):
    tests=data()[1]['test']
    report=[]
    cache={}
    for t,y in zip(tests,output,strict=True):
        require(t['id']==y['id'],'Incorrect binding')
        src=y['text'].strip()
        r=dict(id=t['id'],sha=pin(src),passed=False,category='invalid')
        if whole.permitted(src):
            scores=[]
            for seed in (821,73139):
                seq=list(stream(seed))
                if (src,seed) not in cache:
                    try:
                        cache[src,seed]=simulate(whole.ports.strip_comments(src),seq)[0]
                    except ValueError as exc:
                        if 'Trusted core failed to compile' in str(exc):
                            cache[src,seed]='compile'
                        elif 'Incomplete or unknown' in str(exc):
                            cache[src,seed]='unknown'
                        else:
                            raise
                trace=cache[src,seed]
                if isinstance(trace,str):
                    r.update(category=trace)
                    break
                scores.append([sum(x!=v for x,v in zip(trace,oracle(t['object'],seq,w),strict=True))
                              for w in (t['win'],1-t['win'])])
            if len(scores)==2:
                ok=all(not v[0] for v in scores)
                r.update(passed=ok,errors=scores,category='pass' if ok else
                         'opposite' if all(not v[1] for v in scores) else 'other')
        report.append(r)
    return dict(rows=report)


if __name__=='__main__':
    folder=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,test=data()
        write(folder/'language-controls.json',qualify())
        write(folder/'language-fit.json',train)
        write(folder/'language-test.json',test)
    else:
        results=grade(read(folder/'result.json')['rows'])
        write(folder/'grade.json',results)
        print(folder.name,Counter((r['id'].split('/')[1],r['category']) for r in results['rows']))
