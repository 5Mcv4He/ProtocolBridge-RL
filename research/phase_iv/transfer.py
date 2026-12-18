"""Compare declared goals by actually transferring accepted reference designs."""
from collections import Counter
from itertools import combinations,product
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import suite,budget,boundary,audio_delta
from .audio_suite import require,v,fingerprint


def material(label):
    lib = boundary if label=='pixel' else budget.STUDIES[label+'-budget'][0]
    def one(p):
        if label=='stereo':
            return lib.c.program(p,'reference')
        if label=='pin':
            return lib.check.encode(p,'good')
        return p.program('parallel')
    contracts = list(lib.inventory().values())
    return lib,contracts,[one(p) for p in contracts]


def run(label,prefix):
    lib,contracts,solutions = material(label)
    with TemporaryDirectory() as tmp:
        src = Path(tmp)/suite.CAPABILITIES[label][2]
        for i,j in product(range(len(contracts)),repeat=2):
            p = contracts[j]
            src.write_text(solutions[i])
            g = lib.check.Grader(p,prefix)
            for role in ('public','terminal'):
                z = g.evaluate(src,role)
                require(z['category'] in ('invalid_submission','transition_mismatch',
                            'insufficient_detection','pass'),'Nonfunctional rejection')
                yield dict(source=contracts[i].name,target=p.name,role=role,artifact=z['source_sha256'],
                           grader=v.api.digest(z['verifier']),category=z['category'],reward=z['reward'],
                           **{k:z['observation'][k] for k in ('compile_s','simulation_s')} if 'observation' in z else {})


def analyze(label,rows):
    lib,contracts,solutions = material(label)
    table = {}
    names = [p.name for p in contracts]
    for row in rows:
        i,j,role = row['source'],row['target'],row['role']
        key = i,j,role
        require(j in names and role in ('public','terminal') and key not in table and
                row['artifact']==fingerprint(solutions[names.index(i)]) and
                row['grader']==v.api.digest(lib.check.identity()),'Unbound cross-grade')
        category = row['category']
        verdict = row['reward']
        require(category in ('invalid_submission','transition_mismatch','insufficient_detection','pass')
                and ((verdict is None and category=='invalid_submission' and label=='pin') or
                (verdict in (0,1) and (category=='pass')==bool(verdict) and
                 min(row['compile_s'],row['simulation_s'])>0)),'Unresolved verdict')
        require(i!=j or verdict==1,'Reference rejected at home')
        if label=='stereo':
            require(verdict==int(audio_delta.goal(contracts[names.index(i)])==
                                 audio_delta.goal(contracts[names.index(j)])),'Truth table drift')
        table[key] = verdict
    require(len(table)==2*len(names)**2,'Missing judgments')
    result = Counter()
    for i,j in combinations(names,2):
        a,b = (table[x,y,'terminal'] for x,y in ((i,j),(j,i)))
        if 0 in (a,b):
            result['functional'] += 1
        elif None in (a,b):
            result['interface'] += 1
        else:
            result['both_accepted'] += 1
    return dict(pairs=result,contracts=len(names),files=len(set(solutions)),
                mismatches=sum(table[i,j,'terminal']!=table[i,j,'public'] for i,j in product(names,repeat=2)),
                compile_s=round(sum(r.get('compile_s',0) for r in rows),3),
                simulation_s=round(sum(r.get('simulation_s',0) for r in rows),3))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--build',type=Path)
    args = cli.parse_args()
    data = {} if args.build else v.read(budget.ROOT/'transfer.json')
    for label in suite.GATES:
        if args.build:
            data[label] = list(run(label,args.prefix))
        print(label,analyze(label,data[label]),flush=True)
    if args.build:
        with args.build.open('x') as f:
            json.dump(data,f,separators=(',',':'))
            f.write('\n')
