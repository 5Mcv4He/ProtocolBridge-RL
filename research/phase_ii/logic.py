"""Second functional reading of synthesized and sequential solutions, with symbolic control inputs."""
import argparse
from collections import Counter
import json
from pathlib import Path

from verifier.bitfold_synth.campaign import source_policy as bits
from verifier.status_register.campaign import source_policy as flags
from verifier.independent_formal.campaign import source_policy as accumulator
from .report import STUDY, load, ck
from .bounded import proof
from .audit import require, fingerprint

GUARDS = {'accumulator.sv':accumulator,'status_register.sv':flags,'bitfold.sv':bits}


def bit_table(trailing):
    def count(x):
        digits = f'{x:08b}'
        if trailing:
            return 8-len(digits.rstrip('0'))
        return digits.count('1')
    # Constant packed table avoids memory inference and contains all binary inputs.
    table = ''.join(f'{count(i):x}' for i in reversed(range(256)))
    return f"""
module witness(input [7:0] data, output mismatch, output reached);
wire [3:0] actual;
bitfold dut(data,actual);
wire [1023:0] lut=1024'h{table};
assign mismatch=actual!=lut[data*4 +: 4];
assign reached=lut[data*4 +: 4]==8;
endmodule
"""


def sequential(task):
    if task.startswith('accumulator'):
        action = "8'hff" if 'saturating' in task else 'want+b'
        wiring = """accumulator dut(clk,reset,x,y,b,actual);
wire carry = b > (255-want);
always @(posedge clk)
  if (!reset) want<=0;
  else case ({x,y})
    2,3: want<=b;
    1: want<=carry ? ACTION : want+b;
    default: want<=want;
  endcase
assign reached=seen && reset && !x && y && carry;
""".replace('ACTION',action)
    else:
        tie = int(task.startswith('status_set'))
        wiring = """status_register dut(clk,reset,x,a,b,actual);
genvar i;
for(i=0; i<8; i=i+1) begin
  always @(posedge clk)
    if (!reset) want[i]<=0;
    else case ({a[i],x && b[i]})
      0: want[i]<=want[i];
      1: want[i]<=0;
      2: want[i]<=1;
      3: want[i]<=TIE;
    endcase
end
assign reached=seen && reset && x && a==255 && b==255;
""".replace('TIE',str(tie))
    return """
module witness(input clk, input free_rst_n, input x, input y, input [7:0] a,b,
               output mismatch,output reached);
reg seen=0;
always @(posedge clk) seen<=1;
wire reset=seen && free_rst_n;
reg [7:0] want;
wire [7:0] actual;
assign mismatch=seen && actual!=want;
"""+wiring+'endmodule\n'


def cases():
    visited = set()
    for row in load()[0]:
        file = row['file']
        if file not in GUARDS or not row['submitted']:
            continue
        task = row['task']
        doc = ck.read(STUDY/'training'/(row['trial']+'.json'))
        source = doc['submission']
        require(fingerprint(source)==row['source'] and row['reward']==1,'Review changed origin')
        if file=='bitfold.sv':
            wrapper,depth = bit_table('trailing' in task),1
            path = 'controls/overflow.sv' if 'budget' in task else 'controls/wrong_boundary.sv'
        else:
            wrapper,depth = sequential(task),5
            path = 'workspace/'+file
        if task not in visited:
            visited.add(task)
            negative = (Path('tasks')/task/path).read_text()
            require(not GUARDS[file](negative),'Unsafe control')
            yield task,path,negative,wrapper,depth,'counterexample'
        require(not GUARDS[file](source),'Unsafe solution')
        yield task,row['trial'],source,wrapper,depth,'bounded_pass'


def validate(rows):
    want = list(cases())
    require(len(want)==len(rows)==49,'Incomplete checking')
    for (t,k,src,w,n,status),r in zip(want,rows):
        require((t,k,fingerprint(src),fingerprint(w),n,status)==tuple(r[x] for x in
                ['task','case','source','wrapper','depth','status']),'Different case or result')
        require(r['reached'] and (status=='counterexample')==bool(r['witness']) and r['seconds']>0,
                'No supporting evidence')
    return dict(count=Counter(r['status'] for r in rows),seconds=sum(r['seconds'] for r in rows))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path)
    p.add_argument('--yosys',default='yosys')
    args = p.parse_args()
    if args.out:
        with args.out.open('x') as f:
            for t,k,src,w,n,status in cases():
                r = proof(src,w,n,args.yosys)
                print(json.dumps(dict(case=k,task=t,**r),sort_keys=True),file=f,flush=True)
                require(status==r['status'],'Unexpected result, retain case')
    path = args.out or Path('experiments/phase-ii/logic.jsonl')
    print(json.dumps(validate(list(map(json.loads,path.read_text().splitlines())))))
