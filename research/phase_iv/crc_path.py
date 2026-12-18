"""Diagnose CRC return paths outside grading, including don't-care cycles."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import argparse
import json
import os
import re
import subprocess
from verification_components.rtl_interface_v1.ports import strip_comments
from . import page_suite
from .audio_suite import v,fingerprint,require
from .audio_wire import ROOT


def probe(p):
    tb,vec,n = page_suite.check.steps.material(p,'public')
    start = tb.index(' always @*')
    end = tb.index(' initial',start)
    tb = tb[:start]+"""
 function automatic [15:0] step(input [15:0] x,input [7:0] y);
   integer b;
   begin
    for(b=7;b>=0;b=b-1)
      x=(x<<1)^((x[15]^y[b]) ? 16'h8005 : 16'h0);
    step=x;
   end
 endfunction
 reg [15:0] low,high;
 integer hits,unknowns,equal;
"""+tb[end:]
    tb = tb[:tb.index('   #4;')]+"""
   crc_next=0; #1; low=crc_in;
   crc_next='1; #1; high=crc_in;
   if(i>0 && low!==high) begin
     hits=0; unknowns=0; equal=0;
     for(j=0;j<65536;j=j+1) begin
       crc_next=j; #1;
       if (^crc_in===1'bx) unknowns=unknowns+1;
       if (crc_in===crc_next) equal=equal+1;
       if (step(crc_in,din)===crc_next) hits=hits+1;
     end
     $display("RETURN %0d %0d %0d %0d %0d",i,check_seed,hits,unknowns,equal);
     $finish;
   end
   crc_next=step(low,din); #2; clk=1; #3; clk=0;
  end
  $display("END %0d",i);
  $finish;
 end
endmodule
"""
    return tb,vec,n


def inspect(iv,vl,p,source):
    require(not page_suite.check.policy(source),'Outside profile')
    text = strip_comments(source)
    tb,vec,n = probe(p)
    with TemporaryDirectory() as tmp:
        f = Path(tmp)
        (f/'dut.sv').write_text(text)
        (f/'monitor.sv').write_text(tb)
        (f/'input.mem').write_text(vec)
        original = page_suite.check.steps.material(p,'public')[0]
        (f/'closed.sv').write_text(original)
        iv,vl = iv.resolve(),vl.resolve()
        lib = iv/'lib/ivl'
        def run(argv):
            return subprocess.run(argv,cwd=f,timeout=20,capture_output=True,text=True,
                stdin=subprocess.DEVNULL,env=dict(PATH=os.defpath,TMPDIR=tmp,
                    VERILATOR_ROOT=str(vl/'share/verilator')),check=True)
        start = monotonic()
        report = run([vl/'bin/verilator_bin','--timing','--lint-only','-Wno-fatal',
                      '--top-module','monitor','closed.sv','dut.sv'])
        flagged = '%Warning-UNOPTFLAT:' in report.stderr
        lint = monotonic()-start
        run([iv/'bin/iverilog','-B',lib,'-g2012','-s','monitor','-o','trial','monitor.sv','dut.sv'])
        build = monotonic()-start-lint
        result = run([iv/'bin/vvp','-M',lib,'trial']).stdout.strip().splitlines()[0]
        sim = monotonic()-start-lint-build
        z = dict(lint_s=lint,compile_s=build,simulation_s=sim,warned=flagged,count=n,
                 task=p.name,source=fingerprint(source),probe=fingerprint(tb),rows=fingerprint(vec))
        if result==f'END {n}':
            return dict(z,observed=False)
        match = re.fullmatch(r'RETURN (\d+) ([01]) (\d+) (\d+) (\d+)',result)
        require(match,repr(result[:200]))
        edge,body,hits,unknowns,equal = map(int,match.groups())
        return dict(z,observed=True,edge=edge,body=bool(body),fixed=hits,unknown=unknowns,identity=equal)


def sources():
    for p in page_suite.inventory().values():
        for kind in page_suite.c.LEGAL:
            yield p,p.program(kind),kind
        yield p,page_suite.c.HEADER+'\nassign crc_in=crc_next;\nendmodule\n','loop'
    f = ROOT/'page-budget.jsonl'
    require(v.sha(f)==v.read(f.with_suffix('.json'))['records'],'Trial drift')
    for d in map(json.loads,f.read_text().splitlines()):
        p = page_suite.inventory()[d['slot']['task']]
        if d['schema']=='public-stop-1':
            text = next(e['action']['content'] for e in reversed(d['trace'])
                        if e['executed'] and e['action']['tool']=='edit')
            require(fingerprint(text)==d['trace'][-1]['observation']['source_sha256'],'Mismatch')
        elif d['audit']['reward']==1:
            text = d['submission']
            require(fingerprint(text)==d['audit']['source'],'Different delivery')
        else:
            continue
        yield p,text,d['slot']['trial']


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('iv',type=Path)
    cli.add_argument('vl',type=Path)
    args = cli.parse_args()
    for p,source,case in sources():
        print(json.dumps(dict(case=case,**inspect(args.iv,args.vl,p,source))),flush=True)
