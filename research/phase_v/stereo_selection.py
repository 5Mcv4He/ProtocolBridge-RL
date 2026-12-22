"""Attempt the nine-way controls while ignoring both specifications and starting code."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import freeze, require
from . import diagnostic, response_selection, public_probe
from .stereo_gate import design


def measure(prefix):
    answers = {p:{public_probe.pin(design.encode(w)) for w in design.solutions(p)}
               for p in design.objects()}
    require(sum(map(len,answers.values()))==len(set.union(*answers.values())),
            'One optimum answers multiple questions')
    # Rank a compact library before seeing the actual question.
    choices = sorted([design.encode(design.solutions(p)[0]) for p in answers], key=public_probe.pin)
    entries = diagnostic.register(stereo=True)
    rows = [response_selection.attempt(e,prefix,False,choices=choices,accepted=answers[e[-1]])
            for e in entries.values()]
    require(len({(r['prompt'],r['edits'][0]) for r in rows})==1 and
            all('INVALID' not in r['observations'] for r in rows),'Condition-dependent schedule')
    return rows


def results(rows):
    entries = diagnostic.register(stereo=True)
    totals = []
    for r in rows:
        job = entries.pop(r['config'])[-1]
        keys = {public_probe.pin(design.encode(w)) for w in design.solutions(job)}
        curve = [int(edit in keys) for edit in r['edits']]
        require(curve and len(curve)<=4 and not any(curve[:-1]),'Repeated after passing')
        curve += [curve[-1]]*(4-len(curve))
        require(curve==r['success_by_budget'] and curve[-1]==r['terminal']==r['heldout'],
                'Mismatched outcome')
        totals.append(curve)
    require(not entries,'Incomplete panel')
    return list(map(sum,zip(*totals,strict=True)))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    a = cli.parse_args()
    rows = measure(a.prefix)
    print(results(rows),freeze(a.out,rows))
