"""Build, admit, run and recheck byte-walk controller tasks."""
from dataclasses import asdict
import tempfile
from pathlib import Path
from random import Random
from task_families.byte_walk import design, independent, score, verify
from .matched import v, require, fingerprint

ROOT = Path('experiments/phase-iv5')
GATE = ROOT/'controller-controls.json'
STARTS = ('design','scaffold')+design.FAULTS


def challenge(prefix=None):
    for p in design.targets():
        for role in ('public','terminal','heldout'):
            independent.audit(p,score.schedule(p,role))
        for label in design.LEGAL+STARTS:
            with tempfile.TemporaryDirectory() as tmp:
                file = Path(tmp)/'target.sv'
                file.write_bytes(p.program(label).encode())
                for role in ('public','terminal','heldout'):
                    r = verify.Grader(p,prefix).grade(file,file.parent/role,role)
                    obs = r.get('observation',{})
                    expected = 'pass' if label in design.LEGAL else 'counterexample'
                    require(obs.get('status')==expected and r['reward']==int(expected=='pass'),
                            'No conclusive functional control')
                    yield dict(task=p.name,variant=label,role=role,source=r['source_sha256'],
                               verifier=v.api.digest(r['verifier']),bench=r['bench'],vectors=r['vectors'],
                               **{k:z for k,z in obs.items() if k not in ('expected','actual','index')})


def stable(rows):
    return [{k:z for k,z in r.items() if k not in ('compile_s','simulation_s')} for r in rows]


def catalog():
    gate = v.read(GATE)
    require(len(gate)==108, 'Incomplete controller gate')
    for p in design.targets():
        for k in design.LEGAL+STARTS:
            info = dict(task=p.name,origin=k,kind='byte_walk',spec=fingerprint(p.spec()),
                        initial=fingerprint(p.program(k)),verifier=v.api.digest(verify.Grader.identity()))
            for role in ('public','terminal','heldout'):
                z = gate.pop(0)
                require((z['task'],z['variant'],z['role'],z['source'],z['verifier'])==
                        (p.name,k,role,info['initial'],info['verifier']) and
                        z['status']==('pass' if k in design.LEGAL else 'counterexample'),'Stale gate')
            if k in STARTS:
                yield dict(info,bank=v.sha(GATE),condition=v.api.digest(info)),p


def allocate(label, origins, repeats, seed):
    rng = Random(seed)
    choices = [r for r,p in catalog() if r['origin'] in origins]
    require(len(choices)==4*len(origins),'Check selection')
    for i in range(repeats):
        for row in rng.sample(choices,len(choices)):
            yield dict(row,trial=f"{label}-{i}-{row['task']}-{row['origin']}",
                       arm=row['origin'],feedback='category',
                       limits=asdict(v.Limits(2,False,actions=10,requests=10)))


def materialize(slot,root,prefix=None):
    for row,p in catalog():
        if row.items() <= slot.items():
            require(slot['feedback']=='category' and slot['arm']==row['origin'],'Changed treatment')
            root.mkdir(parents=True,exist_ok=True)
            files = {}
            for name,text in [('spec.md',p.spec()),('target.sv',p.program(row['origin']))]:
                path = root/name
                if not path.exists():
                    path.write_bytes(text.encode())
                require(v.sha(path)==fingerprint(text),'Workspace drift')
                files[name] = path
            return (dict(task_id=p.name,deliverable='target.sv'),files,
                    verify.Grader(p,prefix),verify.Grader.replay)
    raise ValueError('Unknown controller task')
