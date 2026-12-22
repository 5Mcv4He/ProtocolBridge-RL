"""Cross-check a submitted test against both physical policies and reciprocal monitors."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from research.phase_iv6.coverage import freeze,require,digest
from research.phase_ii.audit import fingerprint
from task_families.contrast_trace.verify import design,bench,simulate,observation,Grade
from . import consume


def jobs():
    for pair in design.pairs():
        traces = design.calibration(pair)
        mat,rtl = bench(pair,traces)
        yield dict(task=pair.devices[0].name,control='cross',fragments=len(traces),
                   length=mat[2],source=fingerprint(rtl),bench=fingerprint(mat[0]),
                   vectors=fingerprint(mat[1]),expect=dict(status='pass',observations=mat[2])),mat,rtl


def run(prefix):
    for info,mat,rtl in jobs():
        r = simulate(mat,rtl,prefix)
        yield dict(info,**r)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',required=True,type=Path)
    opt = cli.parse_args()
    print(freeze(opt.out,list(run(opt.prefix))))
