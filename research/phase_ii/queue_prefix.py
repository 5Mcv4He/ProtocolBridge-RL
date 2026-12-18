"""Symbolic prefix challenge for a queued sender, before any frame can complete."""
import argparse
import json
from pathlib import Path

from .bounded import proof
from .audit import require
from task_families.uart_spool_v1.generate import TASKS,source,policy

DEPTH=9


def wrapper(c):
    # On a reachable ready edge, at most one byte can be queued: it was pushed
    # when empty. After taking it the UART cannot finish within this prefix.
    replace=int(c.overflow=='oldest')
    return f"""
module witness(input clk, input push, flush, clear_loss, reset,
               input [7:0] byte_in, output reached, output mismatch);
localparam N={c.depth};
reg [3:0] t=0;
reg [2:0] n;
reg busy, alarm;
reg [N*8-1:0] contents;
wire rst_n=(t!=0) && !reset;
wire tx_ready=!busy;
wire tx_valid,loss;
wire [7:0] tx_data;
spool dut(.*);
wire present=(n!=0) && !flush;
wire take=present && !busy;
wire drop=push && !flush && busy && (n==N);
assign reached=rst_n && drop && clear_loss;
assign mismatch=(t!=0 && loss!=alarm) ||
   (rst_n && (present!=tx_valid || (present && contents[7:0]!=tx_data))) ||
   (t!=0 && !busy && n>1);
always @(posedge clk) begin
  t<=t+1;
  if (!rst_n) begin
    busy<=0; n<=0; alarm<=0; contents<=0;
  end else begin
    alarm<=drop || (alarm && !clear_loss);
    if (take) busy<=1;
    if (flush || take) begin
      n<=push && !flush;
      contents<=byte_in;
    end else if (push && n<N) begin
      contents[n*8+:8]<=byte_in;
      n<=n+1;
    end else if (drop && {replace}) begin
      contents<={{byte_in,contents[N*8-1:8]}};
    end
  end
end
endmodule
"""


def check(c,text,yosys):
    require(not policy(text) and DEPTH<16,'Unsupported prefix or source')
    return proof(text,wrapper(c),DEPTH,yosys)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--yosys',default='yosys')
    p.add_argument('--submissions',action='store_true')
    p.add_argument('--depth',type=int,choices=(2,3))
    args=p.parse_args()
    for c in TASKS:
        if args.depth and c.depth!=args.depth:
            continue
        if not args.submissions:
            for fault in (None,'flush','priority','policy'):
                result=check(c,source(c,fault,shift=c.depth==3),args.yosys)
                print(json.dumps(dict(result,task=c.key,case=fault or 'reference')),flush=True)
                require(result['status']==('bounded_pass' if fault is None else 'counterexample'),
                        'Challenge escaped or valid RTL rejected')
        else:
            from .study import ROOT,review
            directory=ROOT/'spool'
            for r in review(directory):
                if r['task']!=c.key or not r['submitted'] or r['reward'] is None:
                    continue
                text=json.loads((directory/(r['trial']+'.json')).read_text())['submission']
                result=check(c,text,args.yosys)
                require(result['source']==r['source'],'Submission mismatch')
                print(json.dumps(dict(result,task=c.key,case=r['trial'])),flush=True)
