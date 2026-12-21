"""Read the first Standard permutation, without projecting the five-run baseline."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6 import stability
from research.phase_iv6.coverage import read,digest,require
from . import benchmark,submission_audit


def first(folder):
    path = folder/'formal-1.jsonl'
    require(digest(path)=='17bf52ae2db1f9c9830b6708d07cbb1dc9cdf6d632453bf0202e65652a427b73',
            'Changed first permutation')
    seen,versions,rows = set(),{},[]
    roster = benchmark.suite.roster()
    expected = list(benchmark.blocks(roster))[:11]
    for (name,cells),ref in zip(expected,read(path),strict=True):
        require(name==ref['batch'],'Wrong permutation')
        group,_ = benchmark.measure(folder,ref,cells,seen,versions)
        rows.extend(group)
    require(len(rows)==len(versions)==len(roster) and len(seen)==sum(x['requests'] for x in rows),
            'Unmatched trial or response')
    return rows


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('--folder',type=Path,default=benchmark.suite.ROOT/'formal')
    p.add_argument('--prefix',type=Path)
    p.add_argument('--industrial',type=Path)
    a = p.parse_args()
    rows = first(a.folder)
    print(stability.rates(rows))
    if a.industrial:
        require(digest(a.industrial)=='c04d065c510128465d78127b713ee2e99e2d9adec529d4a6b2a3079600b74515',
                'Unexpected industrial audit')
        print(submission_audit.check_first(rows,a.folder,a.prefix,a.industrial))
