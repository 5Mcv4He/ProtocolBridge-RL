"""Reconstruct unlaunched, already assigned slots. This module cannot send requests."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import freeze,require
from . import consume,workbench,research,suite


def remaining():
    base = suite.ROOT/'development'
    refs = list(consume.authenticated(base/'recovery-14.jsonl',
              '40536f68d305941a14975d06e7454a90ad4ad80415aaefcaee6e320628d6c789'))
    order = list(research.blocks(workbench.BANKS['recovery'],3))
    require(len(refs)==14 and [x['batch'] for x in refs]==[b for b,_ in order[:len(refs)]],
            'Not the frozen prefix')
    for name,cells in order[len(refs):]:
        for item,s in cells:
            yield dict(batch=name,config=item['config'],parent=s['parent_trial'],arm=s['arm'],
                       task=s['task'],trial=s['trial'],status='not_launched',reason='resource_guard')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    print(freeze(cli.parse_args().out,remaining()))
