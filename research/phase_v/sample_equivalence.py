"""Bounded pin equivalence on generated controls. Never accepts candidate code."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import run, STDOUT, PIPE
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, require
from task_families.sample_history import design

DEPTH = 17
SCRIPT = ('read_verilog -sv gate.sv; proc; miter -equiv -flatten left right miter; '
          'hierarchy -top miter; opt; check -assert; '
          f'sat -seq {DEPTH} -set-at 1 in_rst 1 -prove trigger 0 -timeout 25 miter')


def cases():
    # All data, valid, observed pins and later resets are unconstrained.
    for c in design.objects():
        opposite = next(p for p in design.objects() if p.device==c.device and
                        p.observer==c.observer and p.mode!=c.mode)
        for role, a, b, same in [
            ('legal',c.source('primary'),c.source('alternate'),True),
            ('fault',c.source('shared'),c.source('rewrite'),True),
            ('invalid_behavior',c.source('shared'),c.source('primary'),False),
            ('rule',c.source('primary'),opposite.source('primary'),False),
        ]:
            # A rule comparison is symmetric. Both faulty expressions are shared.
            if role in ('rule','fault') and c.name>opposite.name:
                continue
            src = a.replace('module target(', 'module left(')+b.replace('module target(', 'module right(')
            require(a!=b and src.count('module left(')==src.count('module right(')==1,'Bad miter')
            yield dict(task=c.name, role=role, left=fingerprint(a), right=fingerprint(b),
                       depth=DEPTH, query=fingerprint(SCRIPT), equal=same),src


def check(yosys):
    version = run([yosys,'-V'],check=True,text=True,stdout=PIPE,timeout=20).stdout.split(' (')[0].strip()
    require(version.startswith('Yosys '),'Unexpected solver')
    for info,src in cases():
        with TemporaryDirectory() as temp:
            Path(temp,'gate.sv').write_text(src)
            p = run([yosys,'-p',SCRIPT],cwd=temp,text=True,stdout=PIPE,stderr=STDOUT,timeout=45)
            equal = p.stdout.count('SAT proof finished - no model found: SUCCESS!')
            different = p.stdout.count('SAT proof finished - model found: FAIL!')
            require(not p.returncode and equal+different==1 and bool(equal)==info['equal'],
                    f"Unexpected result on {info['task']} {info['role']}")
            yield dict(info,solver=version)


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--yosys',type=Path,required=True)
    args = p.parse_args()
    print(freeze(args.out,check(args.yosys.resolve())))
