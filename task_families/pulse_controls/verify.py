"""Full truth surface against imperative state steps. Compile only an allowlisted AST."""
from pathlib import Path
from research.phase_ii import challenge
from research.phase_ii.audit import require,fingerprint
from research.phase_iii import assignment_guard
from research.phase_iii.challenges import observation
from task_families.scan_shadow import verify as receipt
from . import design as d


def pins(values):
    return ''.join(str(int(i)) for i in values)


def prepare(p,raw,role):
    trees = d.parse(p,raw)
    inputs,outputs = p.inputs,p.outputs
    n,m = len(inputs),len(outputs)
    plan = list(range(1<<n))
    if role=='terminal':
        plan.reverse()
    elif role=='heldout':
        plan = [i^(i>>1) for i in plan]
    else:
        require(role=='public','Unknown judge')
    all_rows = []
    expect = dict(status='pass',observations=len(plan))
    actual = p.space.run(trees)
    for j,i in enumerate(plan):
        b = p.space.rows[i]
        gold = pins(p.expected(b))
        got = pins((z>>i)&1 for z in actual)
        if gold!=got and expect['status']=='pass':
            expect = dict(status='counterexample',index=j,check='pins',expected=gold,actual=got)
        all_rows.append(pins(b)+gold+'\n')
    outputs_rtl = ''.join(f'assign {k} = {d.logic.render(t)};\n'
                          for k,t in zip(outputs,trees,strict=True))
    src = (f'module target(input {",".join(inputs)},output {",".join(outputs)});\n'
           +outputs_rtl+'endmodule\n')
    tb = f"""module monitor;
reg [{n+m-1}:0] rows[0:{len(plan)-1}];
reg [{n-1}:0] drives;
wire [{m-1}:0] result;
reg [{m-1}:0] want;
integer i;
target unit({','.join(f'drives[{n-j-1}]' for j in range(n))},
            {','.join(f'result[{m-j-1}]' for j in range(m))});
initial begin
 $readmemb("input.mem",rows);
 for(i=0;i<{len(plan)};i=i+1) begin
  {{drives,want}}=rows[i]; #1;
  if(result!==want) begin
   $display("DIFF %0d pins %b %b",i,want,result);
   $finish;
  end
 end
 $display("COMPLETE {len(plan)}");
 $finish;
end
endmodule
"""
    return (tb,''.join(all_rows),len(plan)),src,expect


class Grade(receipt.Grader):
    @staticmethod
    def identity():
        files = [Path(m.__file__) for m in (d,d.logic,d.semantics,challenge,receipt,assignment_guard)]
        return {str(f.relative_to(Path(__file__).parents[2])):receipt.v.sha(f)
                for f in files+[Path(__file__)]}

    def __init__(self,c,prefix=None):
        self.c,self.prefix,self.files = c,prefix,self.identity()

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Judge changed')
        raw = path.read_bytes()
        info = dict(task_id=self.c.name,source_sha256=receipt.v.sha(path),verifier=self.files,
                    evaluation_role=role,method='pulse-control-v1')
        try:
            m,src,expected = prepare(self.c,raw,role)
        except d.logic.Invalid:
            return dict(info,reward=None,category='invalid_submission',verification_complete=False)
        result = challenge.simulate(self.prefix,m,src)
        require(observation(result)==expected,'Incomplete or inconsistent HDL evaluation')
        passed = result['status']=='pass'
        return dict(info,reward=int(passed),verification_complete=passed,observation=result,
                    category='pass' if passed else 'transition_mismatch',
                    emitted=fingerprint(src),vectors=fingerprint(m[1]),bench=fingerprint(m[0]))
