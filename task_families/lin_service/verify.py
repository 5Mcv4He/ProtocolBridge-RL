"""Exhaustive checking of finite policy fragments, with an independent HDL engine."""
from pathlib import Path

from research.phase_ii import challenge, intervention as v
from research.phase_ii.audit import require, fingerprint
from task_families.sampled_cell.session import stable
from . import controls,logic


def index_iter(role):
    require(role in ('public','terminal','heldout'),'Unknown role')
    if role=='terminal':
        return reversed(range(256))
    if role=='heldout':
        return (i^(i>>1) for i in range(256))
    return iter(range(256))


def errors(c,raw):
    trees = logic.parse(raw,c.inputs,c.outputs)
    result = {}
    for i,bits in enumerate(c.rows()):
        env = dict(zip(c.inputs,bits))
        got = tuple(logic.evaluate(t,env) for t in trees)
        want = c.expected(bits)
        if got!=want:
            result[i] = (want,got)
    return result


def code(bits):
    return int(''.join(map(str,bits)),2)


def circuit(c, trees):
    # All identifiers originate from the contract allowlist. Fully parenthesize.
    assignments = ''.join(f'assign {n} = {logic.render(t)};\n' for n,t in zip(c.outputs,trees))
    return (f'module policy(input {",".join(c.inputs)},output {",".join(c.outputs)});\n'
            +assignments+'endmodule\n')


def material(c,role):
    order = {'public':'i','terminal':'255-i','heldout':'i^(i>>1)'}[role]
    return f"""module monitor;
reg [7:0] pins;
wire {','.join(c.inputs)};
assign {{{','.join(c.inputs)}}}=pins;
wire [2:0] got;
wire [2:0] want;
assign want=reset ? 3'b0 : {{{','.join(controls.equations(c))}}};
policy dut({','.join(c.inputs)},got[2],got[1],got[0]);
integer i;
initial begin
 for (i=0;i<256;i=i+1) begin
  pins={order}; #1;
  if (got!==want) begin
   $display("DIFF %0d decision %h %h",i,want,got);
   $finish;
  end
 end
 $display("COMPLETE 256"); $finish;
end
endmodule
""",'',256


def identity():
    return {p.name:v.sha(p) for p in Path(__file__).parent.glob('*.py')}


class Grader:
    def __init__(self,c,prefix=None):
        self.c = c
        self.prefix = prefix
        self.files = identity()

    def evaluate(self,path,role):
        c = self.c
        base = dict(task_id=c.name, evaluation_role=role, source_sha256=v.sha(path),
                    verifier=self.files, method='lin-service-v1')
        require(self.files==identity(), 'Changed grader')
        order = index_iter(role)
        raw = path.read_bytes()
        try:
            errors_by_word = errors(c,raw)
        except logic.Invalid:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        expected = dict(status='pass',observations=256)
        for i,idx in enumerate(order):
            if idx in errors_by_word:
                want,got = errors_by_word[idx]
                expected = dict(status='counterexample',index=i,check='decision',
                                expected=str(code(want)),actual=str(code(got)))
                break
        rtl = circuit(c,logic.parse(raw,c.inputs,c.outputs))
        monitor = material(c,role)
        obs = challenge.simulate(self.prefix,monitor,rtl)
        require({k:z for k,z in obs.items() if k not in ('compile_s','simulation_s')}==expected,
                f"Unconfirmed role {role} for {c.name}: {obs['status']}")
        good = not errors_by_word
        return dict(base,reward=int(good),category='pass' if good else 'transition_mismatch',
                    verification_complete=good,bench=fingerprint(monitor[0]),
                    emitted=fingerprint(rtl),observation=obs)

    def grade(self,path,dest,role):
        dest.mkdir()
        f = dest/'policy.sv'
        f.write_bytes(path.read_bytes())
        r = self.evaluate(f,role)
        v.save(dest/'result.json',r)
        return r

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and stable(r)==stable(self.evaluate(dest/'policy.sv',role)),
                'Receipt mismatch')
        return r
