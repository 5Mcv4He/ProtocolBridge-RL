"""Post-hoc local error/removal diagnostics; never replace frozen full-task rewards."""
import argparse
from collections import defaultdict
from functools import lru_cache
from itertools import product
from pathlib import Path
import numpy as np
from task_families.stereo_ingress import contract,check
from task_families.lin_service import logic
from .audit import load,dump,file_digest

PINS=tuple(b for b in product((0,1),repeat=len(contract.INPUTS))if not(b[1]and b[2]))
PORTS={c.name:c for c in contract.ports()}

@lru_cache(maxsize=256)
def errors(task,text):
    trees=check.parse(text.encode());c=PORTS[task];bad=set()
    for i,b in enumerate(PINS):
        env=dict(zip(contract.INPUTS,b))
        actual=tuple(logic.evaluate(t,env)for t in trees)
        if actual!=check.isolated(c,b):bad.add(i)
    return frozenset(bad)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',type=Path);p.add_argument('evaluations',type=Path,nargs='+')
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();samples={r['trial']:r for r in load(a.dataset/'evaluation.jsonl')}
    report={}
    for folder in a.evaluations:
        groups=defaultdict(list);records=[]
        for r in load(folder/'results.jsonl'):
            if r['family']!='stereo_mailbox':continue
            sample=samples[r['trial']];before=errors(r['task'],sample['initial'])
            row=dict(trial=r['trial'],stratum=r['stratum'],initial_wrong_rows=len(before),rows=len(PINS))
            try:
                after=errors(r['task'],r['output'])
                row.update(valid=True,remaining_wrong_rows=len(after),
                    eliminated_initial_errors=len(before-after),introduced_errors=len(after-before),
                    elimination_fraction=len(before-after)/len(before),
                    regression_fraction=len(after-before)/(len(PINS)-len(before)))
            except logic.Invalid:
                row.update(valid=False)
            records.append(row);groups[r['stratum']].append(row)
        report[folder.parent.name]=dict(results_sha256=file_digest(folder/'results.jsonl'),records=records,
            strata={k:dict(n=len(g),valid=sum(r['valid']for r in g),
              cases_with_new_errors=sum(r['valid']and r['introduced_errors']>0 for r in g),
              cases_with_all_initial_errors_removed=sum(r['valid']and r['eliminated_initial_errors']==r['initial_wrong_rows']for r in g),
              median_elimination_fraction=float(np.median([r['elimination_fraction']for r in g if r['valid']]))if any(r['valid']for r in g)else None,
              median_regression_fraction=float(np.median([r['regression_fraction']for r in g if r['valid']]))if any(r['valid']for r in g)else None)
              for k,g in groups.items()})
    dump(a.out,dict(method='Post-hoc exhaustive6144 isolated input valuations from original contract; source-specific diagnostic only. Invalid outputs remain invalid; conditional medians disclose valid denominators. Frozen serial+isolated terminal pass@1 remains primary.',
                    models=report))

if __name__=='__main__':main()
