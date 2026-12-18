"""Reapply the revised evaluator, preserving all original scores."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from . import boundary as b
from .audio_suite import v,require,fingerprint
from .audio_wire import ROOT

ROLES = ('public','terminal','heldout')


def replay(iv):
    with TemporaryDirectory() as temp:
        src = Path(temp)/'target.sv'
        def run(p,code,name,role):
            src.write_text(code)
            z = b.Grader(p,iv).evaluate(src,role)
            obs = z['observation']
            require(obs['status'] in ('pass','counterexample'),'Indeterminate')
            if name=='line_owner':
                require(obs['status']=='counterexample' and obs['check']=='alarm','Ineffective mutant')
            return dict(task=p.name,case=name,role=role,source=z['source_sha256'],
                        bench=z['bench'],vectors=z['vectors'],reward=z['reward'],**obs)
        for p in b.inventory().values():
            for role in ROLES:
                for k in b.c.LEGAL+b.c.FAULTS:
                    z = run(p,p.program(k),k,role)
                    require(z['reward']==int(k in b.c.LEGAL),'Control drift')
                    yield z
                if p.adaptive:
                    yield run(p,b.mutant(p),'line_owner',role)
        for d in b.historical():
            p = b.inventory()[d['slot']['task']]
            for role in ROLES[:2]:
                yield run(p,d['submission'],d['slot']['trial'],role)


def audit(rows):
    expected = {}
    for p in b.inventory().values():
        for k in b.c.LEGAL+b.c.FAULTS+(('line_owner',) if p.adaptive else ()):
            text = b.mutant(p) if k=='line_owner' else p.program(k)
            for role in ROLES:
                expected[p.name,k,role] = fingerprint(text),int(k in b.c.LEGAL)
    alt = v.read(ROOT/'alternate-edges.json')
    prior = {t:z for z in alt for t in z['trials']}
    denied = {}
    for d in b.historical():
        trial = d['slot']['trial']
        k,h = d['slot']['task'],d['audit']['source']
        require(prior[trial]['task']==k and prior[trial]['source']==h,'Wrong stress audit')
        good = prior[trial]['status']=='pass'
        if not good:
            denied[trial] = h
        for role in ROLES[:2]:
            expected[k,trial,role] = h,int(good)
    require(len(expected)==len(rows) and len(denied)==2,'Missing historical coverage')
    for z in rows:
        p = b.inventory()[z['task']]
        handle = p.name,z['case'],z['role']
        tb,vec,n = b.transition.material(p,z['role'])
        require(expected.pop(handle)==(z['source'],z['reward']) and z['bench']==fingerprint(tb)
                and z['vectors']==fingerprint(vec) and min(z['compile_s'],z['simulation_s'])>0,
                'Incorrect role, revision or result')
        if z['reward']:
            require(z['status']=='pass' and z['observations']==n,'Early termination')
        else:
            require(z['status']=='counterexample' and z['check']=='alarm' and
                    z['actual']!=z['expected'] and 0<=z['index']<n,'Wrong witness')
            if z['case'] in denied:
                require(z['index']>=b.transition.score.material(p,z['role'])[2] and
                        z['expected']=='0000' and z['actual']=='0011','Different root cause')
    return denied


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--rebuild',type=Path)
    args = cli.parse_args()
    if args.rebuild:
        rows = list(replay(args.prefix))
        with args.rebuild.open('x') as f:
            json.dump(rows,f,indent=2)
            f.write('\n')
    else:
        rows = v.read(ROOT/'display-review.json')
    print(audit(rows))
