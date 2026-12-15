"""Rebuild a reset-control-v3 execution capsule with pre-assertion sampling.

Changing the scoreboard requires new instance controls. This does not lift
any quality hold, change the functional contract or regrade past episodes.
"""
import argparse
from pathlib import Path
import shutil

from task_families.capsule import ROOT, sha, write
from task_families.composed_v2.contract import FAMILY
from task_families.composed_v2.generate import once
from task_families.package import verify

SB = 'verifier/task003/scoreboard.sv'
VIP = 'verifier/task003/vip.sv'
EDGE = '@(negedge tb.clk);tb.reset_stage_active=stage;tb.rst_n=0;'
SAMPLE = '''
 int reset_target=-1,reset_phase=0;
 function void sample_before_reset();
  bit wr;
  reset_target=-1;reset_phase=0;
  if(tb.rst_n!==1 || !active || have_axi) return;
  reset_target=expected_target(expected.addr);
  if(reset_target<0) return;
  wr=expected.xact_type==svt_axi_transaction::WRITE;
  if(tb.psel===(3'b001<<reset_target) && tb.pwrite===wr) begin
   if(tb.penable===0) reset_phase=wr?3:4;
   else if(tb.penable===1 && tb.pready===0) reset_phase=wr?5:6;
  end else if(tb.psel===0 && have_apb) begin
   if(wr && tb.s_bvalid===1 && tb.s_bready===0) reset_phase=7;
   if(!wr && tb.s_rvalid===1 && tb.s_rready===0) reset_phase=8;
  end
  $display("PB_PRE_RESET target=%0d phase=%0d",reset_target,reset_phase);
 endfunction
'''
CREDIT = '''
    if(active && reset_target>=0 && reset_target==expected_target(expected.addr) && reset_phase!=0)
     coverage[$sformatf("x_reset_t%0d_s%0d",reset_target,reset_phase)]=1;
    reset_target=-1;reset_phase=0;
'''


def upgrade(parent, out):
    parent, out = Path(parent), Path(out)
    m = verify(parent)
    if (m['family'] != FAMILY or m.get('control_revision') != 'reset-last-assignment-v1'
            or m.get('execution_adapter') != 'composed-source-environment-v1'
            or 'observer_revision' in m):
        raise ValueError('Expected a v3 composed execution capsule')
    sb = (parent/SB).read_text()
    start = sb.index('    if(active && expected_target(expected.addr)>=0) begin\n     observed_reset_phase=0;')
    stop = sb.index('    discarded=planned-checked-aborted;', start)
    sb = once(sb[:start]+CREDIT+sb[stop:], 'int id,discarded,observed_reset_phase;', 'int id,discarded;')
    sb = once(sb, ' function void before_edge();', SAMPLE+' function void before_edge();')
    vip = once((parent/VIP).read_text(), EDGE, EDGE.replace('tb.reset_stage_active', 'tb.sb.sample_before_reset();tb.reset_stage_active'))
    out.mkdir(parents=True)
    for name in m['files']:
        dest = out/name
        dest.parent.mkdir(exist_ok=True, parents=True)
        if name in (SB, VIP):
            dest.write_text(sb if name == SB else vip)
        else:
            shutil.copyfile(parent/name, dest)
    meta = dict(m, observer_revision='pre-assertion-v4',
                observer_parent_sha256=sha(parent/'family-manifest.json'),
                observer_sources={str(Path(__file__).relative_to(ROOT)):sha(__file__)},
                files={n:sha(out/n) for n in m['files']}, status='candidate_not_admitted')
    write(out/'family-manifest.json', meta)
    return verify(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parent')
    parser.add_argument('out')
    print(upgrade(**vars(parser.parse_args()))['task_id'])
