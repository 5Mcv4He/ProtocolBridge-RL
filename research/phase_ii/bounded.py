"""Symbolic data over fixed, nonempty schedules. No claim about unbounded RTL."""
import argparse
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from time import monotonic

from .audit import fingerprint, require
from .challenge import cases, load

FIFO = 'fifo_checker_d2_v1'
BANK = 'apb_register_r1_rw_pair_wait0_v1'

# Time 1 resets both objects. Yosys SAT observes the register outputs from
# the preceding transition. The free inputs are deliberately not constrained.
QUEUE = """
module witness(input clk, input [7:0] id, input [7:0] retired, output mismatch, output reached);
reg [3:0] step = 0;
always @(posedge clk) step <= step+1;
wire push = step==1 || step==2 || step==3;
wire pop = step==3 || step==4 || step==5;
wire error;
fifo_checker dut(clk, step!=0, push, pop, id, retired, error);
reg [7:0] a,b,c;
reg expected;
always @(posedge clk) begin
  if(step==1) a<=id;
  if(step==2) b<=id;
  if(step==3) c<=id;
  if(step<3) expected<=0;
  if(step==3) expected<=retired!=a;
  if(step==4) expected<=expected || retired!=b;
  if(step==5) expected<=expected || retired!=c;
end
assign reached=step==6 && !expected;
assign mismatch=step!=0 && error!=expected;
endmodule
"""

REGISTER = """
module witness(input clk,input [31:0] word,input [3:0] enable, output mismatch, output reached);
reg [3:0] step = 0;
reg [31:0] data;
reg [3:0] mask;
always @(posedge clk) begin
  step<=step+1;
  if(step==1) begin data<=word; mask<=enable; end
end
wire [31:0] readback;
wire ready,err;
wire access=step==3 || step==5;
wire writing=step==2 || step==3;
bridge dut(clk, step!=0, step>=2, access, writing, 32'h2c,
           data, writing?mask:4'b0, readback, ready, err);
wire [31:0] expected={mask[3]?data[31:24]:8'haa,16'hbbcc,mask[0]?data[7:0]:8'hdd};
assign reached=step==5 && expected!=32'haabbccdd;
assign mismatch=(step>=1 && ready!=access) || (access && err)
             || (step==5 && readback!=expected);
endmodule
"""


def proof(source, wrapper, depth, yosys):
    script = f"""read_verilog -sv dut.sv witness.sv
prep -top witness -flatten
memory_map
opt
check -assert
sat -seq {depth} -set-at {depth} reached 1 -show-inputs -show-outputs
sat -seq {depth} -prove mismatch 0 -show-inputs -show-outputs -dump_json trace.json
"""
    with TemporaryDirectory() as work:
        d = Path(work)
        for name,text in [('dut.sv',source),('witness.sv',wrapper),('proof.ys',script)]:
            (d/name).write_text(text)
        start = monotonic()
        p = run([yosys,'-s','proof.ys'],cwd=d,capture_output=True,text=True,timeout=90)
        log = p.stdout + p.stderr
        require(p.returncode==0 and 'SAT solving finished - model found:' in log,
                'Unreachable schedule or SAT error: '+log[-320:])
        passed = 'SAT proof finished - no model found: SUCCESS!' in log
        failed = 'SAT proof finished - model found: FAIL!' in log
        trace = d/'trace.json'
        require(passed != failed and failed == trace.exists(), 'Uncertain SAT result')
        return dict(status='bounded_pass' if passed else 'counterexample',depth=depth,
                    source=fingerprint(source),wrapper=fingerprint(wrapper),script=fingerprint(script),
                    seconds=monotonic()-start, reached=True,
                    witness=json.loads(trace.read_text()) if failed else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--yosys',default='yosys')
    p.add_argument('--out',required=True,type=Path)
    args = p.parse_args()
    expected = {FIFO: (QUEUE,7,('reject_full_exchange','no_identity_check')),
                BANK: (REGISTER,6,('ignore_strobe','reserved_write'))}
    rows,_ = load()
    checked = 0
    with args.out.open('x') as out:
        for task,name,_,src,guard in cases(rows):
            if task not in expected:
                continue
            wrapper,depth,negatives = expected[task]
            if name not in ('reference','alternate',*negatives):
                continue
            require(not guard(src), 'Unsafe input')
            result = proof(src,wrapper,depth,args.yosys)
            print(json.dumps(dict(task=task,case=name,**result)),file=out,flush=True)
            require((result['status']=='counterexample') == (name in negatives),'Control disagreement')
            checked += 1
    require(checked==8,'Missing control')


if __name__=='__main__':
    main()
