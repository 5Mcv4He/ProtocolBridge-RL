"""Distance from an observed stimulus to a shortest legal full FIFO exchange."""
import argparse
from collections import Counter
from itertools import combinations
import json
from . import probes, study
from .audit import fingerprint,require
from .report import load,STUDY,ck

TASK='diag_shortest_exchange_fifo_checker_d5_v1'


def distance(rows,depth):
    """Unit cost per inserted, deleted or replaced row. Unchanged rows cost zero.

    Exactly d pushes followed by a simultaneous pop/push is necessary at length
    d+1. The retired ID must match the first incoming ID. With that ID fixed,
    every destination position has an independent set of admissible rows.
    Only IDs occurring at either comparison site can improve an alignment.
    """
    def best(head):
        prev=list(range(depth+2))
        for i,(op,x,y) in enumerate(rows,1):
            cur=[i]
            for j in range(depth+1):
                match=(op==3 and y==head) if j==depth else (op==1 and (j or x==head))
                cur.append(min(prev[j+1]+1,cur[j]+1,prev[j]+int(not match)))
            prev=cur
        return prev[-1]
    return min(best(h) for h in {0}|{x for op,x,y in rows if op==1}|{y for op,x,y in rows if op==3})


def analyze(doc):
    text=doc['submission']
    require(doc['terminal']['source_sha256']==fingerprint(text),'Different submission')
    c,n=probes.contract(doc['initial']['spec.md'],doc['initial']['tests.json'])
    require(c.short and c.depth==5 and not (c.trim or c.fix or c.extend),'Different target')
    kind,value=probes.predict(doc['initial'],text)
    require(doc['terminal']['reward']==value,'Different observed outcome')
    if kind=='invalid':
        return dict(kind=kind)
    rows=json.loads(text)
    best=distance(rows,c.depth)
    possible=any(c.outcome(x) for x in combinations(rows,n))
    require(possible==(best==len(rows)-n) and (best==0)==bool(value),'Inconsistent minimum')
    fault=next((j for j,(_,err) in enumerate(c.trace_errors(rows),1) if err),None)
    live=c.trace(rows)[1]
    return dict(kind=kind,rows=len(rows),minimum_changes=best,delete_only=possible,
                prefix_ok=len(rows)>=n and c.outcome(rows[:n]),legal_alarm=fault,
                distinguished=live[0]!=live[1])


def sources(cohort):
    if cohort=='primary':
        base=STUDY/'training'
        rows=load()[0]
    else:
        base=study.ROOT/cohort
        rows=study.review(base)
    for r in rows:
        if r['task']==TASK and r['submitted']:
            doc=ck.read(base/(r['trial']+'.json'))
            require(r['source']==fingerprint(doc['submission']),'Origin drift')
            yield r,doc


def report(cohort):
    items=[dict(trial=r['trial'],source=r['source'],**analyze(doc)) for r,doc in sources(cohort)]
    missed=[r for r in items if r['kind'] not in ('pass','invalid')]
    return dict(cohort=cohort,submissions=len(items),outcomes=Counter(r['kind'] for r in items),
                unsuccessful_valid=len(missed),deletable=sum(r['delete_only'] for r in missed),
                suffix_only=sum(r['prefix_ok'] for r in missed),
                edits=Counter(r['minimum_changes'] for r in missed),items=items)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cohort',choices=('primary','block1','repeat'))
    print(json.dumps(report(p.parse_args().cohort),indent=2))
