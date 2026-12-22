"""Screen for non-overlapping accepted answers without losing one arm of a pair."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path

from research.phase_iv6.coverage import require,freeze
from .production_audit import PROGRAM,RETEST,accepted,retest,roster


def choose(blocks):
    """Exact small-panel set packing. Prefer the first tied subset in release order."""
    options = []
    for block in blocks:
        sets = [accepted(job) for job in block]
        if sum(map(len,sets))==len(set.union(*sets)):
            options.append((block,set.union(*sets)))
    require(len(options)<=20,'Exhaustive screen is limited to small panels')
    for count in range(len(options),-1,-1):
        for selection in combinations(options,count):
            if all(a.isdisjoint(b) for (_,a),(_,b) in combinations(selection,2)):
                return [p.name for block,_ in selection for p in block]


def decisions():
    cases = list(roster())
    for bank in (PROGRAM,RETEST):
        for family in sorted({p.family for _,p,_,_ in cases}):
            jobs = [p for m,p,_,b in cases if b is bank and p.family==family and m['start']=='blank']
            blocks = ([(p,) for p in jobs] if bank is PROGRAM else
                      [pair for pair in retest.groups() if pair[0].family==family])
            require(jobs==[p for block in blocks for p in block],'Unmatched pair')
            selected = choose(blocks)
            for block in blocks:
                conflict = any(accepted(a)&accepted(b) for a,b in combinations(block,2))
                for p in block:
                    overlap = [q.name for q in jobs if q.name in selected and q!=p
                               and accepted(q)&accepted(p)]
                    keep = p.name in selected
                    require(not keep or not overlap,'Shared answer in selected cohort')
                    yield dict(task=p.name,panel=bank.stem,family=family,keep=keep,
                               configs=[m['config'] for m,q,_,_ in cases if p==q],
                               shared_with=overlap,block=[q.name for q in block],
                               reason='selected' if keep else 'within_pair' if conflict else 'between_blocks')


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    print(freeze(parser.parse_args().out,decisions()))
