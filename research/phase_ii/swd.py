"""Bounded SWD turnaround and capture challenges, generated from the public port contract."""
from argparse import ArgumentParser
from pathlib import Path
import json

from verifier.swd_read.campaign import source_policy
from .challenge import simulate
from .audit import fingerprint, require
from .report import STUDY, ck, load

ROOT = Path('tasks/swd_read_v1')


def schedule():
    # reset, host drives, host bit, expected ownership, expected output, payload
    for i, word in enumerate((1, 0x80000003, 0xffffffff, 0, 0x0345600a, 0x80ff03f2)):
        if i in (0, 4):
            for _ in range(2 if not i else 4):
                yield 0, 1, 1, 0, 0, 0
        if i % 2 == 0:
            for b in [1]*((50,63,79)[i//2])+[0]*(2+i):
                yield 1, 1, b, 0, 0, word
        for b in (1,0,1,0,0,1,0,1):
            yield 1, 1, b, 0, 0, word
        # Disturb the payload before the next rising edge. No new line reset on odd reads.
        yield 1, 0, 0, 0, 0, word ^ 0xFFFFFFFF
        bits = [int(x) for x in reversed(format(word, '032b'))]
        for j,b in enumerate([1,0,0]+bits+[sum(bits)%2]):
            yield 1, 0, 0, 1, b, word ^ (0x80808080 >> (j%8))
        yield 1, 0, 0, 0, 0, word


def material(phase):
    require(phase in (1, 9),'Unknown phase')
    vectors = list(schedule())
    data = ''.join(''.join(map(str,row[:-1]))+format(row[-1],'032b')+'\n' for row in vectors)
    n = len(vectors)
    bench = f"""\
`timescale 1ns/1ps
module monitor;
reg clk=0,swclk=0,rst_n,drive,host,owned,want;
reg [31:0] payload;
wire dout,oe;
tri1 swdio;
assign swdio=drive ? host : 1'bz;
assign swdio=oe ? dout : 1'bz;
swd_read dut(clk,rst_n,swclk,swdio,payload,dout,oe);
reg [36:0] rows[0:{n-1}];
integer i;
initial begin
  #{phase};
  forever begin clk=1; #5; clk=0; #5; end
end
initial begin
  $readmemb("input.mem",rows);
  for(i=0;i<{n};i=i+1) begin
    {{rst_n,drive,host,owned,want,payload}}=rows[i];
    if(i==0) #500;
    swclk=1;
    #100;
    repeat(40) begin
      if(oe!==owned) begin $display("DIFF %0d direction %b %b",i,owned,oe); $finish; end
      if(owned && dout!==want) begin $display("DIFF %0d response %b %b",i,want,dout); $finish; end
      #10;
    end
    swclk=0;
    if(i+1<{n}) begin
      {{rst_n,drive,host,owned,want,payload}}=rows[i+1];
      repeat(50) begin
        #9.5;
        if(oe!==rows[i][33]) begin $display("DIFF %0d direction %b %b",i,rows[i][33],oe); $finish; end
        if(oe && dout!==rows[i][32]) begin $display("DIFF %0d response %b %b",i,rows[i][32],dout); $finish; end
        #0.5;
      end
      // The following iteration starts at the rising edge.
    end
  end
  $display("COMPLETE {n}");
  $finish;
end
endmodule
"""
    return bench, data, n


def cases():
    for f in (ROOT/'reference.sv',ROOT/'alternate.sv',*sorted((ROOT/'controls').glob('*.sv'))):
        yield f.stem, f.read_text(), 'pass' if f.parent==ROOT else 'counterexample'
    for r in load()[0]:
        if r['task'] != ROOT.name or not r['submitted']:
            continue
        rec=ck.read(STUDY/'training'/(r['trial']+'.json'))
        require(rec['initial']['spec.md']==(ROOT/'spec.md').read_text() and
                fingerprint(rec['submission'])==r['source'], 'Wrong SWD material')
        yield r['trial'], rec['submission'], {0:'counterexample',1:'pass'}.get(r['reward'])


def run(prefix):
    for name,src,expected in cases():
        require(not source_policy(src), 'Unsupported SWD source')
        for phase in (1,9):
            bench,data,n=material(phase)
            result=simulate(prefix,(bench,data,n),src)
            yield dict(case=name,phase_ns=phase,source=fingerprint(src),bench=fingerprint(bench),
                       vectors=fingerprint(data),prediction=expected,**result)
            require(result['status']==expected,'Review discrepancy before continuing')


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path)
    for row in run(parser.parse_args().prefix):
        print(json.dumps(row,sort_keys=True),flush=True)
