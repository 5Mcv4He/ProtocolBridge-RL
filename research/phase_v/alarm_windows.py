"""Post-hoc measurement. Enumerate the observed word, not the entire state space."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import require,freeze
from . import alarm_assessment as audit

WINDOWS = ('cancel','first','second')
VERSION = 'observation-window-v1'


def shape(case):
    # Pack payload into bits 7:0 on both devices, regardless of interface order.
    if case.device.family=='display_monitor':
        return 11, """
  target dut(.clk(clk),.rst(rst),.valid(active),.sof(active),.eol(1'b0),.pixel(8'd7),
             .got_active(word[8]),.got_bad_line(word[9]),.got_complete(word[10]),
             .got_value(word[7:0]),.bad(bad));"""
    require(case.device.family=='sampled_receiver','Unsupported device')
    return 13, """
  target dut(.clk(clk),.rst(rst),.cancel(1'b0),.ack(1'b0),.start(active),.launch(active),
             .path(2'b0),.heavy(1'b0),.late(1'b0),.tag(7'd7),.got_busy(word[8]),
             .got_done(word[9]),.got_bad_frame(word[10]),.got_full(word[11]),
             .got_lost(word[12]),.got_payload(word[7:0]),.bad(bad));"""


def bench(case):
    width,connect = shape(case)
    # A clean reset, then an accepted start. Cancel mid-flight. All expected device
    # pins must now be zero through two idle cycles. Corrupt only one observation.
    return f"""module probe;
  reg clk=0, rst, active;
  reg [{width-1}:0] word;
  wire bad;
  integer row,offset,i;
  {connect}
  task tick;
    begin #4; clk=1; #5; clk=0; #1; end
  endtask
  initial begin
    for(offset=0;offset<3;offset=offset+1)
      for(row=0;row<{1<<width};row=row+1) begin
        rst=1; active=0; word=0; tick;
        rst=0; active=1; tick; active=0;
        for(i=0;i<3;i=i+1) begin
          rst=(i==0); word=(i==offset)?row:0;
          #3; if(i==offset) $write("%b",bad);
          tick;
        end
      end
    $display("");
    $finish(0);
  end
endmodule
"""


def observe(case,text,prefix):
    require(not case.bank.engine.Grade(case.device).policy(text),'Out of scope HDL')
    lib = prefix.resolve()/'lib/ivl'
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p/'probe.sv').write_text(bench(case))
        (p/'target.sv').write_text(audit.sim.ports.strip_comments(text))
        for tool,flags in [('iverilog',['-B',lib,'-g2012','-s','probe','-o','unit','probe.sv','target.sv']),
                           ('vvp',['-M',lib,'unit'])]:
            run = subprocess.run([prefix.resolve()/'bin'/tool,*flags],cwd=p,timeout=20,
                                 env={'PATH':os.defpath,'TMPDIR':tmp},capture_output=True,
                                 stdin=subprocess.DEVNULL,check=True,text=True)
    output = run.stdout.strip()
    size = 1<<shape(case)[0]
    require(len(output)==3*size and set(output)<=set('01xz'),'Incomplete observations')
    return {k:output[i*size:(i+1)*size] for i,k in enumerate(WINDOWS)}


def errors(word,window,level):
    require(window in WINDOWS and level in audit.entry.tasks.LEVELS,'Invalid rule')
    masked = window=='cancel' and level!='strict' or window=='first' and level=='release'
    return {i for i,x in enumerate(word) if x!=str(int((i>>8 if masked else i)!=0))}


def compare(before,after,level):
    for k in WINDOWS:
        n = len(before[k])
        require(len(after[k])==n,'Mismatched alphabets')
        a,b = errors(before[k],k,level),errors(after[k],k,level)
        yield dict(window=k,inputs=n,wrong_before=len(a),wrong_after=len(b),
                   repaired=len(a-b),lost=len(b-a),retained=n-len(a|b),
                   unknown=sum(x in 'xz' for x in after[k]),actual=sha256(after[k].encode()).hexdigest())


def study(prefix):
    verified,initial = set(),{}
    for case,r,doc in audit.decisions():
        key = (case.device.name,case.level)
        if key not in verified:
            verified.add(key)
            for ref in case.bank.engine.design.LEGAL:
                result = observe(case,case.reference(ref,case.level),prefix)
                for rule in audit.entry.tasks.LEVELS:
                    mismatch = sum(len(errors(result[k],k,rule)) for k in WINDOWS)
                    # Only 255 nonzero payloads with all flags low distinguish each
                    # changed window. Every other observation requires agreement.
                    width = {v:i for i,v in enumerate(audit.entry.tasks.LEVELS)}
                    require(mismatch==255*abs(width[rule]-width[case.level]),'Wrong contrast')
        if r['initial'] not in initial:
            initial[r['initial']] = observe(case,doc['initial']['target.sv'],prefix)
        stats = []
        if r['submitted']:
            stats = list(compare(initial[r['initial']],observe(case,doc['submission'],prefix),case.level))
        yield dict(version=VERSION,trial=r['trial'],rule=case.level,source=r['source'],initial=r['initial'],
                   family=r['family'],reward=r['reward'],bench=audit.sim.fingerprint(bench(case)),stats=stats)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',required=True,type=Path)
    args = parser.parse_args()
    print(freeze(args.out,list(study(args.prefix))))
