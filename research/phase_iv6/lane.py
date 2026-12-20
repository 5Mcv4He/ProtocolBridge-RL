"""Prove the signed output cone in isolation from the sequential sample history."""
from pathlib import Path
from task_families.edge_contracts.design import Contract
from .coverage import require

HEADER = """module filter_lane(input logic [7:0] sample_in, prior, older,
                   output logic [7:0] sample_out, output logic clipped);
"""
BASE = Path('verifier/bitfold_synth')


def lane(name):
    text = Contract('saturating_fir').source(name)
    if name=='alternative':
        decl = """wire signed [31:0] a = {{24{prior[7]}},prior}, b = {{24{older[7]}},older};
integer sum,mag,frac,rounded;
"""
        tail = """assign sample_out = rounded>127?127:rounded < -128 ? 128 : rounded;
assign clipped = rounded>127 || rounded < -128;
"""
        require('sample_out<='+tail.split(' = ')[1].split(';')[0]+';' in text and
                '(rounded>127 || rounded < -128)' in text,'Alternative changed')
    else:
        decl = """wire signed [7:0] p = prior, q = older;
wire signed [7:0] x = sample_in;
integer total, base, rem, scaled;
"""
        tail = 'always_comb begin\n  clipped=0;\n  if (scaled > 127)'+text.split(
            'if (scaled > 127)')[1].split('else sample_out<=scaled[7:0];')[0]+(
            'else sample_out=scaled[7:0];\nend\n')
        tail = tail.replace('<=','=')
    return HEADER+decl+'always_comb'+text.split('always_comb')[1].split('always_ff')[0]+tail+'endmodule\n'


def scripts():
    return {k:(BASE/k).read_text().replace('bitfold','filter_lane') for k in ('dc.tcl','proof.tcl')}


def narrow():
    """Reconstruct a rejected extraction, not the qualified reference."""
    return lane('alternative').replace(
        'wire signed [31:0] a = {{24{prior[7]}},prior}, b = {{24{older[7]}},older};',
        'wire signed [7:0] a = prior, b = older;')


def cases():
    yield 'narrow',narrow(),lane('reference')
    for name in ('reference','first','second','compound'):
        yield name,lane('alternative'),lane(name)


def witness(source,prefix):
    from research.phase_ii import challenge
    from research.phase_iii.challenges import observation
    # Signed prior=-1 gives +3/4, which rounds to +1. Accidental widening to
    # unsigned 255 instead gives -765/4, requiring negative saturation.
    tb = """module monitor;
wire [7:0] sample_out;
wire clipped;
filter_lane dut(8'd0,8'hff,8'd0,sample_out,clipped);
initial begin
  #1;
  if ({sample_out,clipped}!==9'b000000010)
    $display("DIFF 0 out 000000010 %b",{sample_out,clipped});
  else $display("COMPLETE 1");
  $finish;
end
endmodule
"""
    return observation(challenge.simulate(prefix,(tb,'',1),source))


def audit(prefix=None, simulate=False):
    from .coverage import ROOT, read, digest
    from hashlib import sha256
    path = ROOT/'filter-lane.jsonl'
    require(digest(path)=='70ef441d40a2d9653e0dcbe2a65c3ac738052b0215cfecdc4b4461041fa11173',
            'Changed logic proof')
    seconds = dict(dc=0,fm=0)
    for (k,ref,src),r in zip(cases(),read(path),strict=True):
        files = {**scripts(),'reference.sv':ref,'candidate.sv':src}
        require(r['control']==k and r['files']=={f:sha256(b.encode()).hexdigest() for f,b in files.items()},
                'Source or proof input changed')
        require(all(r['structure'][x]=='1' for x in
                    ('ANALYZE','ELABORATE','LINK','DESIGN','COMPILE','WRITE','DONE'))
                and r['structure']['UNMAPPED']==r['structure']['REGISTERS']=='0',
                'Not a mapped combinational cone')
        q = r['proof']
        good = k=='reference'
        require(q['exit_code']==0 and q['equivalent']==good and q['verification_complete']==good
                and q['passing_points']+q['failing_points']==9 and (q['failing_points']==0)==good,
                'Incomplete or contradictory cone check')
        for tool in seconds:
            require(r[tool]['rc']==0 and r[tool]['seconds']>0,'Missing tool result')
            seconds[tool] += r[tool]['seconds']
    if simulate:
        require(witness(narrow(),prefix)==dict(status='counterexample',index=0,check='out',
                    expected='000000010',actual='100000001') and
                all(witness(lane(key),prefix)==dict(status='pass',observations=1)
                    for key in ('reference','alternative')),'Signedness observation changed')
    return seconds


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path)
    print(audit(parser.parse_args().prefix,True))
