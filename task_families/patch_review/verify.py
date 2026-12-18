"""Drive both regenerated circuits and check the observed direction of change."""
from itertools import combinations
from functools import lru_cache
from pathlib import Path
from research.phase_ii import challenge, intervention as v
from research.phase_ii.audit import require, fingerprint
from task_families.service_interaction import verify as harness
from . import contract


def identity(t):
    return dict(adapter=v.sha(Path(__file__)),schema=v.sha(Path(contract.__file__)),
                runner=v.sha(Path(challenge.__file__)),parent=v.sha(Path(harness.__file__)),
                prior=fingerprint(t.prior),revised=fingerprint(t.revised),
                old=v.api.digest(sorted(t.old)),new=v.api.digest(sorted(t.new)))


@lru_cache(maxsize=128)
def distance(t):
    # Independent shell walk, from single-bit flips outwards.
    for k in range(1,t.width+1):
        for flips in combinations(range(t.width),k):
            x = t.target
            for i in flips:
                x ^= 1<<i
            if x in t.new and x not in t.old:
                require(t.minimum==k,'Wrong certificate')
                return k
    raise ValueError('Unreachable regression')


def direction(t,x):
    old,new = x in t.old,x in t.new
    count = sum(a!=b for a,b in zip(t.label(x),t.label(t.target),strict=True))
    status = ('prior_wrong' if old else 'revised_ok' if not new else
              'pass' if count==distance(t) else 'far')
    require(status==t.result(x),'Misclassified stimulus')
    return status


def drive(t,x,role):
    """Three schedules share the truth table. No unseen-fault claim."""
    from task_families.sampled_cell.generate import Cell
    from task_families.lin_service.contract import Contract
    from task_families.sampled_service.contract import Contract as Joined
    n = t.width
    receiver = t.profile=='keep-study'
    if receiver:
        c = Cell(t.kind)
        m = 1
        wire = 'p'
        outputs = ['a','b']
        template = 'decide'
        def answer(bits):
            return int(c.truth(bits))
    else:
        base = Joined if t.profile=='join-study' else Contract
        c = base(t.kind,t.variant)
        m = len(c.outputs)
        wire = ','.join(f'p[{k}]' for k in reversed(range(n)))
        outputs = [','.join(f'{side}[{k}]' for k in reversed(range(m))) for side in 'ab']
        template = 'policy'
        def answer(bits):
            return int(''.join(str(int(b)) for b in c.expected(bits)),2)
    sources = [d.replace('module '+template+'(','module '+tag+'(')
               for tag,d in zip(('prior','revised'),(t.prior,t.revised),strict=True)]
    dut = '\n'.join(sources)
    step = {'public':1,'terminal':2,'heldout':3}[role]
    seq = [x] if x is not None else range(1<<n)
    words = []
    for i in seq:
        bits = tuple(map(int,t.label(i)))
        expected = answer(bits)
        words.append(t.label(i)+f'{expected:0{m}b}'+str(int(i in t.old))+str(int(i in t.new)))
    count = len(words)
    tb = f"""module monitor;
reg [{n-1}:0] p;
wire [{m-1}:0] a,b;
reg [{n+m+1}:0] patterns[0:{count-1}];
reg [{m-1}:0] want; reg old_bad,new_bad;
prior u0({wire},{outputs[0]});
revised u1({wire},{outputs[1]});
integer i;
initial begin
 $readmemb("input.mem",patterns);
 for(i=0;i<{count};i=i+1) begin
  {{p,want,old_bad,new_bad}}=patterns[i]; #{step};
  if ((a!=want)!==old_bad || (b!=want)!==new_bad) begin
   $display("DIVERGED %0d",i);
   $finish;
  end
 end
 $display("COMPLETE {count}");
 $finish;
end
endmodule
"""
    return (tb,'\n'.join(words)+'\n',count),dut


def activity(t,x,role,prefix=None,simulate=True):
    mat,rtl = drive(t,x,role)
    out = dict(bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),dut=fingerprint(rtl),
               checked=mat[2])
    if simulate:
        obs = challenge.simulate(prefix,mat,rtl)
        require(obs['status']=='pass' and obs['observations']==mat[2],'Unconfirmed behavior')
        out['observation'] = obs
    return out


class Grader(harness.Grader):
    def __init__(self,task,prefix=None):
        self.task,self.prefix,self.binding = task,prefix,identity(task)

    def evaluate(self,path,role):
        t = self.task
        require(self.binding==identity(t) and role in ('public','terminal','heldout'),
                'Changed verifier')
        h = v.sha(path)
        x = t.parse(path.read_bytes())
        base = dict(task_id=t.name,evaluation_role=role,source_sha256=h,
                    verifier=v.api.digest(self.binding))
        if x is None:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        proof = activity(t,x,role,self.prefix)
        require(v.sha(path)==h,'Changed input')
        outcome = direction(t,x)
        ok = outcome=='pass'
        return dict(base,**proof,reward=int(ok),category='pass' if ok else 'insufficient_detection',
                    verification_complete=True,cause=outcome,
                    evidence_sha256=v.api.digest([t.name,x,outcome,proof['vectors']]))
