"""Controlled X2P-001 replay. Change only DUT-facing idle payloads in a new snapshot."""
from pathlib import Path
from hashlib import sha256
import re
from scripts import legacy_score_v1 as legacy
from research.bridge_acceptance import controls, replace
from scripts.legacy_score_v1 import sha, read, require

TB = 'verifier/v3/tb.sv'
OLD = Path('experiments/activity-v3/strobe-challenge.json')
FIELDS = {'awaddr':('aw',32,"32'hffff_fffc"),'wdata':('w',32,"32'hffff_ffff"),
          'wstrb':('w',4,"4'hf"),'araddr':('ar',32,"32'hffff_fffc")}


def instrument(text):
    """Keep VALID-high payload unchanged and expose raw samples for independent replay."""
    for field,(channel,width,mask) in FIELDS.items():
        current = f'axi_if.master_if[0].{field}'
        valid = f's_{channel}valid'
        accepted = f'{valid} && s_{channel}ready'
        text = replace(text,f' assign s_{field}={current};',f""" logic [{width-1}:0] accepted_{field};
 always @(posedge clk) begin
   if(!rst_n) accepted_{field} <= '0;
   else if({accepted}) accepted_{field} <= s_{field};
 end
 assign s_{field}={valid} ? {current} : (accepted_{field} ^ {mask});""")
    sample = """ always @(posedge clk) begin
   if(!rst_n) $display("IDLE_RESET");
   else begin
     if(s_awvalid && s_awready) $display("IDLE_A %h",s_awaddr);
     if(s_wvalid && s_wready) $display("IDLE_W %h %h",s_wdata,s_wstrb);
     if(s_arvalid && s_arready) $display("IDLE_R %h",s_araddr);
     if(psel && !penable)
       $display("IDLE_SETUP %b %b%b%b %h %h %h %h %h %h %h",pwrite,
          s_awvalid,s_wvalid,s_arvalid,s_awaddr,s_wdata,s_wstrb,s_araddr,paddr,pwdata,pstrb);
   end
 end
"""
    return replace(text,' bridge dut(.*);',sample+' bridge dut(.*);')


def snapshot(original,folder,create=False):
    old = legacy.snapshot(original)
    tb = instrument((old/TB).read_text()).encode()
    expected = dict(read(legacy.FREEZE)['files'])
    expected[TB] = sha256(tb).hexdigest()
    if create:
        folder.mkdir(parents=True)
        for name in expected:
            target = folder/name
            target.parent.mkdir(exist_ok=True,parents=True)
            with target.open('xb') as f:
                f.write(tb if name==TB else (old/name).read_bytes())
    actual = {str(p.relative_to(folder)):sha(p) for p in folder.rglob('*') if p.is_file()}
    require(actual==expected and not any(p.is_symlink() for p in folder.rglob('*')),'Changed snapshot')
    return expected[TB]


def plan():
    jobs = dict(controls())
    selected = ['strobe','reference','address','data','address_first_zero']
    digests = {k:sha256(jobs[k].encode()).hexdigest() for k in selected}
    old, = read(OLD)['jobs']
    require(digests['strobe']==old['source_sha256'] and old['reward']==1,'Wrong historical source')
    return dict(snapshot=sha(legacy.FREEZE),prior=sha(OLD),candidates=digests,
                terminal_suite=old['suite_sha256'],max_builds=len(selected),max_cases=22,
                scope='Fixed sources only. Same original terminal scenarios, altered inactive AXI payloads. '
                      'Stop at first contradictory or unclassified outcome. No model requests.')
