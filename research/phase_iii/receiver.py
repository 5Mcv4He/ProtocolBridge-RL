"""Independent consumption of the characterized receiver experiment."""
import argparse
import json
from collections import Counter
from pathlib import Path

from task_families.sampled_cell.session import Grader, stable
from .cells import analyze, conditions, controls, exchange, fingerprint, generate, require, v, verify

ROOT = Path('experiments/phase-iii')


def controls_check(prefix=None, simulate=False):
    path = ROOT/'controls.jsonl'
    jobs = [json.loads(line) for line in path.read_text().splitlines()]
    want = {}
    for kind in generate.RULES:
        obj = generate.Cell(kind)
        for name,raw in controls.examples(obj):
            for role in ('public','terminal'):
                want[obj.name,name,role] = obj, raw
    require(len(jobs)==len(want), 'Missing controls')
    for job in jobs:
        case = job['control']
        role = job['role']
        cell,raw = want.pop((job['task'],case,role))
        terms = verify.parse(cell,raw)
        bench, _, n = verify.material(cell,role)
        require(fingerprint(raw.decode())==job['source']
                and fingerprint(verify.render(cell,terms))==job['source_rtl']
                and fingerprint(bench)==job['bench'], 'Changed control')
        obs = job['observation']
        good = case in ('reference','disjoint')
        require(job['reward']==int(good) and job['verification_complete']==good
                and job['category']==('pass' if good else 'transition_mismatch')
                and min(obs['compile_s'],obs['simulation_s'])>0, 'Wrong control')
        from .cells import failures
        missed = failures(cell,raw.decode())
        if good:
            require(not missed and obs['observations']==job['checked']==n and obs['status']=='pass',
                    'Incomplete activity')
        else:
            key = min(missed) if role=='public' else max(missed)
            pos = int(key,2) if role=='public' else n-int(key,2)-1
            out = cell.truth(tuple(map(int,key)))
            require(obs['status']=='counterexample' and obs['check']=='decision'
                    and job['checked']==pos+1 and obs['index']==pos
                    and obs['expected']==str(out) and obs['actual']==str(1-out), 'Wrong witness')
        if simulate:
            new = verify.judge(cell,raw,role,prefix)
            require(stable(new)=={k:stable(job)[k] for k in new}, 'Changed simulation')
    return len(jobs)


def assignment():
    for cell,name,seed,label in conditions():
        g = Grader(cell)
        identity = dict(kind=cell.kind,task=cell.name,initial=fingerprint(seed),
                        spec=fingerprint(cell.spec()), origin=name,verifier=v.api.digest(g.source),
                        bank=g.bank)
        yield dict(identity, condition=v.api.digest(identity), arm='A', trial=label,
                   limits=vars(v.Limits(4,False)), feedback='category')


def review(root, slots):
    require({p.stem for p in root.glob('*.json')}=={s['trial'] for s in slots},
            'Unplanned cohort')
    seen = set()
    rows = []
    for slot in slots:
        data = v.read(root/(slot['trial']+'.json'))
        require(data['slot']==slot, 'Mismatched assignment')
        for call in data['calls']:
            key = call['response']['id']
            require(key not in seen, 'Reused request')
            seen.add(key)
        rows.append(analyze(data))
    return rows


def summary(rows):
    totals = {k:round(sum(r[k] for r in rows),3) for k in
              ('submitted','tests','requests','tokens','cache_tokens','seconds','grade_seconds',
               'repair_opportunity_chain','submitted_untested','exhausted','hints','repeated_hints')}
    return dict(starts=len(rows), outcomes=dict(Counter(r['category'] for r in rows)),**totals)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--simulate',action='store_true')
    p.add_argument('--prefix',type=Path)
    a = p.parse_args()
    print('controls',controls_check(a.prefix,a.simulate))
    print('initial',summary(review(ROOT/'cells',list(assignment()))))
