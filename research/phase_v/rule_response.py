"""Offline diagnostic. Replay the same candidate under both contracts and both observers' drives."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from research.phase_iv6.coverage import require,freeze
from . import consume,observed_rules as old,release,rule_pairs as rp

OBSERVED = '684bbb16f4f72b9ec7e0c488f96529cad5706b4733e8da3e0da9203de94dc1ed'


def stimuli(bank,p,q):
    regular = rp.surfaces(bank,p,q)
    if not p.observer:
        return [regular]
    # The original trace always drives the first device. Also drive the second.
    steps = bank.engine.Grade(p).steps
    seq = [tuple(map(int,r)) for r in (steps.drivers(p,'public') if bank.stem=='supervisors'
                                      else steps.drivers(p,*steps.STAGES['public']))]
    pins = [[tuple(map(int,b)) for b in steps.predict(d,seq)] for d in (p,q)]
    io = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
    sides = []
    for observed in pins:
        drive = [x+y for x,y in zip(seq,observed,strict=True)]
        def view(expected):
            alarm = [(int(x!=y),) for x,y in zip(observed,expected,strict=True)]
            return rp.sim.edge_audit.separate(rp.sim.pack(io,drive,alarm,1))
        sides.append(tuple(view(v) for v in pins))
    require(sides[0]==regular and sides[0]!=sides[1],'No reciprocal observation')
    return sides


def check(bank,ds,sides,text,prefix):
    return [[rp.sim.run(bank,p,m,text,prefix)['status']=='pass'
             for p,m in zip(ds,side,strict=True)] for side in sides]


def classify(checks,side):
    require(side in (0,1) and len(checks) in (1,2) and
            all(len(c)==2 and sum(c)<=1 for c in checks),'Ambiguous contrast')
    if all(c[side] for c in checks):
        return 'own'
    if all(c[1-side] for c in checks):
        return 'opposite'
    return 'neither'


def replay(root,prefix):
    indexed = old.index(root)
    data = release.DATA/'results'
    pairs = list(consume.authenticated(data/'observed-rules.jsonl',OBSERVED))
    panel = consume.authenticated(data/'rule-pairs.jsonl',rp.PIN)
    with TemporaryDirectory() as tmp:
        src = Path(tmp)/'target.sv'
        for (bank,p,q),meta in zip(rp.pairs(),panel,strict=True):
            ds = [p,q]
            require(meta['tasks']==[d.name for d in ds],'Unmatched rules')
            sides = stimuli(bank,p,q)
            require(meta['vectors']==[rp.fingerprint(m[1]) for m in sides[0]],'Stimulus drift')
            if p.observer:
                for i,d in enumerate(ds):
                    for kind in bank.engine.design.LEGAL:
                        checks = check(bank,ds,sides,d.source(kind),prefix)
                        require(classify(checks,i)=='own','Legal control rejected')
            for pair in pairs:
                if pair['tasks']!=meta['tasks']:
                    continue
                for i,trial in enumerate(pair['trials']):
                    if pair['contrast'][i] is None:
                        continue
                    r = indexed[ds[i].name,pair['origin'],pair['round']]
                    require(r['trial']==trial and r['current_reward']==pair['rewards'][i],'Trial drift')
                    path = release.DATA/r['study_role']/r['window']/'records.jsonl'
                    text = consume.single(x for x in rp.read(path) if x['slot']['trial']==trial)['submission']
                    require(rp.fingerprint(text)==r['source'],'Changed source')
                    checks = check(bank,ds,sides,text,prefix)
                    require(checks[0][i]==pair['contrast'][i],'Failed prior reproduction')
                    group = classify(checks,i)
                    far = None
                    if group=='opposite':
                        src.write_bytes(text.encode())
                        far = rp.score(meta,bank,ds[1-i],p,q,src,prefix)
                        require(far['reward'] in (0,1),'Cannot assess alternate rule')
                    yield dict(trial=trial,source=r['source'],side=i,task=ds[i].name,observer=p.observer,
                               start=pair['origin'],reward=r['current_reward'],checks=checks,
                               opposite_grade=far,classification=group,
                               reciprocal=[rp.fingerprint(m[1]) for m in sides[1]] if p.observer else None)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    rows = list(replay(args.root,args.prefix))
    require(len({r['trial'] for r in rows})==len(rows)==557,'Incomplete replay')
    print(Counter((r['observer'],r['classification'],r['reward']) for r in rows))
    print(freeze(args.out,rows))
