"""Bounded reset-relative comparisons. Use only generated controls."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from subprocess import run,DEVNULL
from tempfile import TemporaryDirectory
from time import monotonic
from research.phase_iv6.coverage import freeze
from task_families.transaction_paths.score import slices as score_slices
from .stream_audit import cohorts,design,require,fingerprint

SCRIPT = """read_verilog -sv miter.sv
prep -top compare -flatten
opt
check -assert
sat -seq 8 -set-at 1 rst 1 -set-at 8 rst 0 -show-inputs
sat -seq 8 -set-at 1 rst 1 -prove mismatch 0 -show-inputs -show-outputs
"""


def miter(p,a,q,b):
    require(p.header==q.header,'Interface mismatch')
    observed = [(w,'got_'+n) for w,n in p.outputs] if p.observer else []
    inputs = [(1,'clk')]+p.inputs+observed
    outputs = [(1,'bad')] if p.observer else p.outputs
    ports = [design.decl('input',w,n) for w,n in inputs]+['output mismatch']
    width = sum(w for w,_ in outputs)
    before = ','.join(n for w,n in inputs)
    return '\n'.join([p.source(a).replace('module target(', 'module left('),
                      q.source(b).replace('module target(', 'module right('),
                      'module compare('+','.join(ports)+');',
                      f'wire [{width-1}:0] x,y;',
                      f'left l({before},'+','.join(score_slices('x',outputs))+');',
                      f'right r({before},'+','.join(score_slices('y',outputs))+');',
                      'assign mismatch = x != y;','endmodule',''])


def cases():
    for group in cohorts():
        for p in group:
            yield p,'primary',p,'alternate',True
            yield p,'primary',p,'state',False
        yield group[0],'shared',group[0],'rewrite',True
        for p,q in combinations(group,2):
            yield p,'primary',q,'primary',False


def compare(tool):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/'flow.ys').write_text(SCRIPT)
        for p,a,q,b,expect in cases():
            src = miter(p,a,q,b)
            (root/'miter.sv').write_text(src)
            start = monotonic()
            proc = run([str(tool.resolve()),'-Q','-s','flow.ys'],cwd=root,stdin=DEVNULL,
                       timeout=60,capture_output=True,text=True)
            elapsed = monotonic()-start
            log = proc.stdout
            passed = log.count('SAT proof finished - no model found: SUCCESS!')
            failed = log.count('SAT proof finished - model found: FAIL!')
            require(not proc.returncode and log.count('SAT solving finished - model found:')==1
                    and passed+failed==1 and bool(passed)==expect,'Inconclusive proof '+p.name+a+b)
            yield dict(left=p.name,right=q.name,a=a,b=b,depth=8,seconds=elapsed,
                       status='bounded_pass' if passed else 'counterexample',
                       rtl=fingerprint(src),script=fingerprint(SCRIPT),log=fingerprint(log))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('yosys',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    print(freeze(args.out,list(compare(args.yosys))))
