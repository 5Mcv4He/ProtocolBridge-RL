"""Write a fresh workspace. Invoke the local simulator only with --check."""
import argparse
from pathlib import Path
import json

from task_families.sampled_cell.generate import Cell, RULES, generate
from task_families.sampled_cell.controls import examples
from task_families.sampled_cell.session import Grader
from .receiver import controls_check


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind', choices=RULES)
    p.add_argument('output',type=Path)
    p.add_argument('--start',choices=('constant_high','ignore_settling','priority_or_state'),
                   default='constant_high')
    p.add_argument('--check',action='store_true')
    p.add_argument('--prefix', type=Path)
    args = p.parse_args()
    cell = Cell(args.kind)
    controls_check()
    if args.check:
        print(json.dumps(Grader(cell,args.prefix).evaluate(args.output/'decision.json','public')))
    else:
        seed = dict(examples(cell))[args.start].decode()
        print(json.dumps(generate(cell,args.output,seed)))


if __name__=='__main__':
    main()
