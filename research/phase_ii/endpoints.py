"""Recheck public receiver and scoreboard submissions at their declared observation boundaries."""
import argparse
import json
from pathlib import Path
from task_families.spmi_scoreboard_v1.score import parse
from .bounded import proof
from .report import ck, load, STUDY
from .audit import require, fingerprint

HEADER = """
module scoreboard(input [3:0] target, input [7:0] base_addr,offset,
 input reading,known,input [7:0] observed,expected,output [11:0] slot,output alarm);
"""
WRAPPER = """
module witness(input [3:0] target, input [7:0] base_addr,offset,
 input reading,known,input [7:0] observed,expected,output reached,output mismatch);
wire [11:0] slot;
wire alarm;
wire legal=offset<16 && offset<=255-base_addr;
wire [11:0] index={target,base_addr}+offset;
wire different=|(observed^expected);
scoreboard dut(target,base_addr,offset,reading,known,observed,expected,slot,alarm);
assign reached=legal && reading && known && different && offset==15 && index==4095;
assign mismatch=legal && (slot!=index || alarm!=(reading ? (known ? different : 0) : 0));
endmodule
"""


def inputs(file):
    for row in load()[0]:
        if row['file']==file and row['submitted']:
            data = ck.read(STUDY/'training'/(row['trial']+'.json'))
            require(row['source']==fingerprint(data['submission']) and row['reward']==1,
                    'Changed target')
            yield row['trial'],data['submission']


def cases():
    for key,src in inputs('scoreboard.sv'):
        yield key,src,'bounded_pass'
    for key,slot,guard in [('offset','target, base_addr','reading && known'),
                           ('target',"4'h0, base_addr + offset",'reading && known'),
                           ('unknown','target, base_addr + offset','reading')]:
        yield key,'assign slot = {'+slot+'}; assign alarm = '+guard+' && observed != expected;', 'counterexample'


def wrapped(src):
    return HEADER+parse(src.encode()).decode()+'\nendmodule\n'


def uart(frames):
    require(len(frames) in range(1,9) and all(type(x)==int and 0<=x<256 for x in frames),
            'Invalid sequence')
    def swap(x):
        return (x & 126) + ((x & 1)<<7) + (x>>7)
    last = [None]+frames[:-1]
    return dict(truncate=[x & 127 for x in frames]!=frames,
                exchange=[swap(x) for x in frames]!=frames,
                loss=[x for x,y in zip(frames,last) if x!=y]!=frames,
                edge=[x^int(y is not None and y>=128>x) for x,y in zip(frames,last)]!=frames,
                triple=any(a==b and b>=128>c for a,b,c in zip(frames,frames[1:],frames[2:])))


def validate(rows):
    items = list(cases())
    require(len(rows)==len(items)==9,'Missing proof')
    for (key,src,expected),r in zip(items,rows):
        require((key,expected,fingerprint(src),fingerprint(wrapped(src)),fingerprint(WRAPPER))==
                (r['case'],r['status'],r['initial'],r['source'],r['wrapper'])
                and r['depth']==1 and r['reached'] and
                bool(r['witness'])==(expected=='counterexample'),'Unexpected result')
    sequences = {k:uart(json.loads(src)) for k,src in inputs('frames.json')}
    require(len(sequences)==6 and all(all(x.values()) for x in sequences.values()),'Review coverage')
    return dict(sequences=sequences,seconds=sum(z['seconds'] for z in rows))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path)
    p.add_argument('--yosys',default='yosys')
    args = p.parse_args()
    if args.out:
        with args.out.open('x') as f:
            for key,src,expected in cases():
                result = proof(wrapped(src),WRAPPER,1,args.yosys)
                print(json.dumps(dict(case=key,initial=fingerprint(src),**result),sort_keys=True),
                      file=f,flush=True)
                require(expected==result['status'],'Unexpected outcome')
    path = args.out or Path('experiments/phase-ii/endpoints.jsonl')
    print(json.dumps(validate(list(map(json.loads,path.read_text().splitlines())))))
