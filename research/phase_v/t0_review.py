"""Read the public training audit at a fixed Git object without importing its code."""
import csv
import json
import subprocess
from collections import defaultdict
from itertools import product
from research.phase_iv6.coverage import require
from task_families.stereo_ingress import check,contract
from .semantics import Space

REV = '8db83c6ff9502d83784feaaaed0e2a7dd33e2fef'


def review():
    def source(name):
        return subprocess.check_output(['git','show',REV+':experiments/phase-t0/'+name],text=True)
    def rows(name):
        return list(csv.DictReader(source(name+'.csv').splitlines()))
    split = rows('split')
    train = [r for r in split if r['partition']=='train']
    main = [r for r in split if r['partition']=='main']
    def values(rs,k):
        return {r[k] for r in rs}
    counts = {k:len(values(train,k)) for k in train[0]}
    overlap = {k:len(values(train,k)&values(main,k)) for k in ('input','prompt','initial','target','label')}
    cases = defaultdict(list)
    for r in rows('cases'):
        if not r['case'].startswith('M'):
            cases[r['run']].append(r)
    scores = {}
    for run,group in cases.items():
        require(set(r['case'] for r in group)=={f'{s}{i}' for i in range(1,9) for s in 'SCX'}
                and len(group)==24,'Incomplete primary panel')
        passed = [r for r in group if r['terminal']==r['heldout']=='pass']
        scores[run] = dict(n=len(group),passes=len(passed),identical=sum(int(r['matches_consistent'])
            for r in passed),cross=sum(r['case'][0]=='X' for r in passed),
            sparse_failures=sum(r['case'][0]=='X' and r['disagreements']=='5'
                                and r['terminal']=='transition_mismatch' for r in group))
    contracts = {r['contract'] for r in cases['formal15-base'] if r['case'][0]=='S'}
    domain = Space(tuple(contract.INPUTS),tuple(contract.OUTPUTS),
                   tuple(b for b in product(range(2),repeat=13) if not (b[1] and b[2])))
    functions = {domain.signature(domain.pack(check.isolated(c,b) for b in domain.rows))
                 for c in contract.ports() if c.name in contracts}
    require(len(contracts)==counts['contract']==len(functions)==8,'Check the eight training rules')
    gradients = json.loads(source('gradients.json'))
    require(all(g['updated']==(g['before']!=g['after']) for g in gradients),'Inconsistent update')
    steps = defaultdict(list)
    for row in rows('steps'):
        steps[row['run']].append(row)
    speed = {k:round(sum(int(r['tokens']) for r in g)/sum(float(r['seconds']) for r in g),2)
             for k,g in steps.items()}
    return dict(commit=REV,train=len(train),primary=len(main),distinct=counts,overlap=overlap,
                rules=len(functions),legal_rows=len(domain.rows),scores=scores,tokens_per_step_second=speed,
                sampled=sum(len(g['rewards']) for g in gradients),groups=len(gradients),
                updates=sum(g['updated'] for g in gradients))


if __name__=='__main__':
    print(json.dumps(review(),sort_keys=True))
