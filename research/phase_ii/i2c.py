"""Independent open-drain master for the byte and word delivery contracts."""
from argparse import ArgumentParser
import json
from pathlib import Path
from task_families.i2c_sink_v1.isolated import controls
from verifier.i2c_sink.campaign import source_policy
from .audit import fingerprint, require
from .challenge import simulate
from .report import STUDY, ck, load


def schedule(word):
    for idx,frame in enumerate(([0xC3], [0x01,0x80], [0xFE,0,0x55],
                                [(i*71+110)%256 for i in range(17)])):
        yield 'start', int(idx in (0,3)), 0, 0
        for j,byte in enumerate([0xA4,*frame]):
            due = j and (not word or j%2==0)
            value = byte + ((frame[j-2]<<8) if due and word else 0)
            for bit in reversed(range(8)):
                valid = int(due and bit==0)
                yield 'data', byte>>bit&1, valid, value if valid else 0
            yield 'ack', 1, 0, 0
        yield 'stop', 0, 0, 0


def material(mode,phase):
    require(phase in (1,9) and mode in ('word','byte'), 'Unsupported condition')
    events=list(schedule(mode=='word'))
    codes={'start':0,'data':1,'ack':2,'stop':3}
    data=''.join(f'{codes[k]:02b}{level}{due}{value:016b}\n' for k,level,due,value in events)
    n=len(events)
    bench=f"""\
`timescale 1ns/1ps
module monitor;
reg clk=0,rst_n=0,scl=1,host=1,pending=0,ack=0;
wire drive,valid;
wire [15:0] value;
wire sda=host & ~drive;
i2c_sink dut(clk,rst_n,scl,sda,drive,valid,value);
reg [19:0] rows[0:{n-1}];
integer i,age,total=0;
time fall_at;
reg [15:0] expected;
initial begin
  #{phase};
  forever begin clk=1; #5; clk=0; #5; end
end
task mismatch(input string field,input [17:0] want,input [17:0] seen);
  begin $display("DIFF %0d %s %h %h",i,field,want,seen); $finish; end
endtask
always @(drive) if(rst_n) begin
  if(scl || $time-fall_at<300 || $time-fall_at>1000)
    mismatch("window",1,0);
  if(drive!==ack) mismatch("ownership",ack,drive);
end
always @(posedge clk) begin
  #0.2;
  if(!rst_n) begin
    if({{drive,valid,value}}!==18'd0) mismatch("reset",0,{{drive,valid,value}});
  end else begin
    if(valid!==1'b0) begin
      if(valid!==1'b1 || !pending) mismatch("unexpected",0,valid);
      if(value!==expected) mismatch("payload",expected,value);
      total=total+1;
      pending=0;
    end
    if(pending) begin
      age=age+1;
      if(age>=8) mismatch("missing",1,0);
    end
  end
end
initial begin
  $readmemb("input.mem",rows);
  for(i=0;i<{n};i=i+1) begin
    if(rows[i][19:18]==0) begin
      if(rows[i][17]) begin rst_n=0; #100; rst_n=1; end
      #5000; host=0; #5000;
    end else begin
      ack=(rows[i][19:18]==2);
      fall_at=$time;
      scl=0;
      #1300;
      if(drive!==ack) mismatch("ack",ack,drive);
      host=rows[i][17];
      #3700;
      expected=rows[i][15:0];
      pending=rows[i][16];
      age=0;
      scl=1;
      #5000;
      if(rows[i][19:18]==3) begin host=1; #5000; end
    end
  end
  if(total=={sum(row[2] for row in events)}) $display("COMPLETE {n}");
  $finish;
end
endmodule
"""
    return bench,data,n


def cases():
    for mode in ('byte','word'):
        root=Path('tasks')/f'i2c_sink_{mode}_v1'
        for f in (root/'reference.sv',root/'alternate.sv',*sorted((root/'controls').glob('*.sv'))):
            yield mode,f.stem,f.read_text(),'pass' if f.parent==root else 'counterexample'
    for r in load()[0]:
        if r['task'] not in {f'i2c_{a}_{m}_v1' for a in ('completion','sink')
                             for m in ('byte','word')} or not r['submitted']:
            continue
        rec=ck.read(STUDY/'training'/(r['trial']+'.json'))
        require(rec['initial']['spec.md']==(Path('tasks')/r['task']/'spec.md').read_text() and
                fingerprint(rec['submission'])==r['source'],'Wrong I2C material')
        yield r['task'].split('_')[2],r['trial'],rec['submission'],{0:'counterexample',1:'pass'}.get(r['reward'])


def isolated():
    for mode in ('byte','word'):
        for name,src in controls(mode).items():
            yield mode,name,src,'counterexample'


def run(prefix, isolate=False):
    for mode,name,src,expected in (isolated() if isolate else cases()):
        require(not source_policy(src),'Unsupported I2C source')
        for phase in (1,9):
            bench,data,n=material(mode,phase)
            result=simulate(prefix,(bench,data,n),src)
            yield dict(mode=mode,case=name,phase_ns=phase,source=fingerprint(src),
                       bench=fingerprint(bench),vectors=fingerprint(data),prediction=expected,**result)
            if isolate:
                target = 'payload' if name=='payload_only' else 'reset'
                require(result.get('check')==target,'Masked defect')
            require(result['status']==expected,'Review discrepancy before continuing')


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--isolate',action='store_true')
    args=parser.parse_args()
    for row in run(args.prefix,args.isolate):
        print(json.dumps(row,sort_keys=True),flush=True)
