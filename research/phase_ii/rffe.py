"""RFFE ordinary reads. Distinguish driving zero, releasing the line and holding state."""
from argparse import ArgumentParser
from pathlib import Path
import json

from verifier.rffe_register.campaign import source_policy
from .audit import fingerprint, require
from .challenge import simulate
from .report import STUDY, ck, load


def transactions(mode):
    require(mode in ('rw','w1c'),'Bad update policy')
    initial=0 if mode=='rw' else 255
    state=[initial]*16
    yield 'reset',0,0
    for turn in range(2):
        for a in range(16):
            byte = 13*a+17 if not turn else 1<<(a%8)
            yield 'write',a,byte
            state[a] = byte if mode=='rw' else state[a] & ~byte
        for a in reversed(range(16)):
            yield 'read',a,state[a]
    yield 'reset',0,0
    for a in range(16):
        yield 'read',a,initial


def bits(value,n):
    data=format(value, f'0{n}b')
    return data+str(1-data.count('1')%2)


def material(mode):
    rows=list(transactions(mode))
    data=''.join(str(int(op=='reset'))+str(int(op=='read'))+
                 bits((0x160 if op=='read' else 0x140)+addr,12)+bits(value,8)+'\n'
                 for op,addr,value in rows)
    n=len(rows)
    bench=f"""\
`timescale 1ns/1ps
module monitor;
reg clk=0,rst_n=0,sclk=0,host=0,drive=0;
wire dout,oe;
tri physical;
assign physical=drive ? host : 1'bz;
assign physical=oe ? dout : 1'bz;
wire sdata=(physical===1'b1);
rffe_register dut(clk,rst_n,sclk,sdata,dout,oe);
always #1 clk=~clk;
reg [23:0] rows[0:{n-1}];
integer i,b;
reg allowed=0;
always @(oe) if(rst_n && !allowed && oe!==0) begin
    $display("DIFF %0d owner 0 %b",i,oe); $finish;
end
task send(input reg v);
begin
    #100; host=v; #400; sclk=1; #500; sclk=0;
end
endtask
initial begin
  $readmemb("input.mem",rows);
  for(i=0;i<{n};i=i+1) begin
    if(rows[i][23]) begin
      rst_n=0; #110;
      if(oe!==0) begin $display("DIFF %0d reset 0 %b",i,oe); $finish; end
      rst_n=1;
    end else begin
      drive=1; host=1; #500; host=0; #500;
      for(b=21;b>=9;b=b-1) send(rows[i][b]);
      if(!rows[i][22]) for(b=8;b>=0;b=b-1) send(rows[i][b]);
      send(0);
      #2; drive=0;
      if(rows[i][22]) begin
        #498;
        allowed=1;
        for(b=8;b>=0;b=b-1) begin
          sclk=1; #500;
          if(physical!==rows[i][b]) begin
            if(b>0) $display("DIFF %0d data %b %b",i,rows[i][b],physical);
            else $display("DIFF %0d parity %b %b",i,rows[i][b],physical);
            $finish;
          end
          sclk=0; #500;
        end
        if(physical!==0) begin $display("DIFF %0d park 0 %b",i,physical); $finish; end
        sclk=1; #500; sclk=0; #13;
        if(oe!==0) begin $display("DIFF %0d release 0 %b",i,oe); $finish; end
        allowed=0;
      end
    end
    #2100;
  end
  $display("COMPLETE {n}");
  $finish;
end
endmodule
"""
    return bench,data,n


def cases():
    for mode in ('rw','w1c'):
        root=Path('tasks')/f'rffe_register_{mode}_v1'
        for f in (root/'reference.sv',root/'alternate.sv',*sorted((root/'controls').glob('*.sv'))):
            yield mode,f.stem,f.read_text(),'pass' if f.parent==root else 'counterexample'
    for r in load()[0]:
        if r['task'] not in ('rffe_register_rw_v1','rffe_register_w1c_v1') or not r['submitted']:
            continue
        rec=ck.read(STUDY/'training'/(r['trial']+'.json'))
        require(rec['initial']['spec.md']==(Path('tasks')/r['task']/'spec.md').read_text() and
                fingerprint(rec['submission'])==r['source'],'Wrong RFFE material')
        yield (r['task'].split('_')[2],r['trial'],rec['submission'],
               'compile_error' if r['category']=='compile_error' else
               {0:'counterexample',1:'pass'}.get(r['reward']))


def run(prefix):
    for mode,name,src,expected in cases():
        require(not source_policy(src),'Unsupported RFFE source')
        bench,data,n=material(mode)
        result=simulate(prefix,(bench,data,n),src)
        yield dict(mode=mode,case=name,source=fingerprint(src),
                   bench=fingerprint(bench),vectors=fingerprint(data),prediction=expected,**result)
        # VCS can reject overlapping always_ff drivers at elaboration even when
        # Icarus executes them. Never equate the two failure mechanisms.
        if expected=='compile_error':
            require(result['status'] in ('counterexample','compile_error'),
                    'Review differing compiler behavior')
        else:
            require(result['status']==expected,'Review discrepancy before continuing')


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path)
    for row in run(parser.parse_args().prefix):
        print(json.dumps(row,sort_keys=True),flush=True)
