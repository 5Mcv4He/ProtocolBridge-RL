"""Six signed interface budgets with paired construction, completion and repair."""
from dataclasses import asdict
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import json

from task_families.io_envelope import design,check
from .matched import v,require,fingerprint

ROOT = Path('experiments/phase-iv5')
GATE = ROOT/'timing-controls.json'
MEASUREMENTS = ROOT/'timing-measured.json'
ARMS = ('blank','inputs','outputs','hold','setup')


def controls():
    for p in design.targets():
        g = check.Grader(p)
        examples = {k:p.start(k) for k in ARMS+('reference','reverse','swapped')}
        for key in 'abyz':
            for part in (0,1):
                for offset in (-1,1):
                    value = p.limits()
                    value[key][part] += offset
                    examples[f'{key}-{part}-{offset}'] = json.dumps(value)
        for k,raw in examples.items():
            with TemporaryDirectory() as tmp:
                path = Path(tmp)/'constraints.json'
                path.write_text(raw)
                verdicts = []
                for role in ('public','terminal','heldout'):
                    z = g.grade(path,path.parent/role,role)
                    expected = None if k=='blank' else int(k in ('reference','reverse'))
                    require(z['reward']==expected and g.replay(path.parent/role,role,v.sha(path))==z,
                            'Wrong bound')
                    verdicts.append(v.api.digest(z))
                yield dict(task=p.name,origin=k,reward=expected,initial=v.sha(path),
                           spec=fingerprint(p.spec()),roles=verdicts)


def catalog():
    bank = v.read(GATE)
    require(bank==list(controls()),'Stale timing gate')
    measurements = v.read(MEASUREMENTS)
    require(len(measurements)==18,'Incomplete timing controls')
    for p in design.targets():
        for k in ('reference','hold','setup'):
            item, = [z for z in measurements if z['task']==p.name and z['label']==k]
            raw = p.start(k).encode()
            require(item['measured']==check.jobs.parse(raw) and item['artifact']==fingerprint(p.start(k))
                    and item['sdc']==fingerprint(check.jobs.render(raw).decode())
                    and item['checks']==8 and item['valid']==(k=='reference'),'Unbound timing control')
        for k in ARMS:
            row = dict(task=p.name,kind='io_envelope',origin=k,spec=fingerprint(p.spec()),
                       initial=fingerprint(p.start(k)),verifier=v.api.digest(check.identity()))
            yield dict(row,condition=v.api.digest(row),bank=v.sha(GATE),industrial=v.sha(MEASUREMENTS))


def panel():
    rng = Random(4536)
    grouped = {}
    for s in catalog():
        grouped.setdefault(s['task'],[]).append(s)
    for i in range(10):
        for key in rng.sample(sorted(grouped),len(grouped)):
            for s in rng.sample(grouped[key],len(ARMS)):
                yield dict(s,trial=f"timing-{i}-{key}-{s['origin']}",feedback='category',arm=s['origin'],
                           limits=asdict(v.Limits(2,False,actions=10,requests=10)))


def materialize(slot,root,prefix=None):
    p, = [p for p in design.targets() if p.name==slot['task']]
    k = slot['origin']
    require(k in ARMS and slot['bank']==v.sha(GATE) and slot['industrial']==v.sha(MEASUREMENTS)
            and slot['verifier']==v.api.digest(check.identity()) and slot['kind']=='io_envelope'
            and slot['feedback']=='category','Timing profile drift')
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for key,text,name in [('spec.md',p.spec(),'spec'),('constraints.json',p.start(k),'initial')]:
        f = root/key
        if not f.exists():
            f.write_bytes(text.encode())
        require(v.sha(f)==slot[name]==fingerprint(text),'Timing input drift')
        files[key] = f
    return dict(task_id=p.name,deliverable='constraints.json'),files,check.Grader(p),check.Grader.replay
