"""Post-hoc reset patches based only on declarations and the starting assignment."""
from argparse import ArgumentParser
from pathlib import Path
import re

from research.phase_iv6.coverage import require,freeze
from . import alarm_tasks as tasks


def patch(start,flags_only):
    signals = re.findall(r'\binput\s+logic\s+(\[[^\]]+\]\s+)?(got_\w+)\b',start)
    use = [name for width,name in signals if not width or not flags_only]
    require(use and len(use)==len(set(use)),'No unambiguous observation set')
    reset = r"(\bbad\s*=\s*(?:rst\s*\?\s*)?)(?:1'b0|0)(?=\s*[;:])"
    changed,n = re.subn(reset,lambda m:m[1]+'(|{'+','.join(use)+'})',start)
    require(n==1,'Expected a unique alarm suppression')
    return changed


def study(prefix):
    by_start = {}
    for row,case,start in tasks.panel().values():
        by_start.setdefault(start,[]).append((row,case))
    for start,problems in by_start.items():
        require(len(problems)==3 and {c.level for r,c in problems}==set(tasks.LEVELS),'Incomplete triple')
        for flags_only in (False,True):
            candidate = patch(start,flags_only)
            scores = {}
            for row,case in problems:
                checks = [case.grade(candidate,k,prefix) for k in ('terminal','heldout')]
                require(all(c['category'] in ('pass','counterexample') for c in checks),
                        'Nonfunctional baseline')
                scores[case.level] = [c['reward'] for c in checks]
            yield dict(initial=tasks.semantics.key(start),initial_sha256=tasks.sim.fingerprint(start),
                       flags_only=flags_only,
                       output=tasks.sim.fingerprint(candidate),scores=scores)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',required=True,type=Path)
    opt = cli.parse_args()
    print(freeze(opt.out,list(study(opt.prefix))))
