"""Repair real discovery-page failures. Require both checksum bytes in each role."""
from dataclasses import asdict
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from research.phase_ii import challenge
from research.phase_iv import page_path,page_revision
from task_families.sampled_cell.session import stable
from . import tail_check
from .matched import v,require,fingerprint

ROOT = Path('experiments/phase-iv5')
STARTS = ROOT/'tail-starts.json'
GATE = ROOT/'tail-controls.json'
ROLES = ('public','terminal','heldout')


def material(role,shift):
    i = ROLES.index(role)
    mask = (1<<(i*3+shift)) if shift is not None else 0
    tb,_,n = tail_check.probe(mask)
    data = b'ONFI'+bytes((x+31*i)%256 for x in range(250))
    raw = data+(tail_check.checksum(data)^mask).to_bytes(2,'little')
    return tb,''.join(f'{b:02x}\n' for b in raw),n


def extra(prefix,src,role):
    results = []
    for shift in (None,0,8):
        item = material(role,shift)
        z = challenge.simulate(prefix,item,src)
        require(z['status']=='pass' or (z['status']=='counterexample' and
                z['check']=='publish' and z['index']==255),'Inconclusive checksum check')
        results.append(dict(status=z['status'],material=v.api.digest(item)))
    return results


class Grader(page_path.Grader):
    method = 'page-checksum-halves-1'

    @classmethod
    def identity(cls):
        return {**super().identity(),**{'research/phase_iv5/'+p.name:v.sha(p)
             for p in (Path(__file__),Path(tail_check.__file__))}}

    def evaluate(self,path,role):
        r = super().evaluate(path,role)
        if r['reward']==1:
            r['checks'] = extra(self.prefix,path.read_text(),role)
            if any(m['status']!='pass' for m in r['checks']):
                r.update(reward=0,verification_complete=False,category='transition_mismatch')
        return r


def cases():
    records = v.read(STARTS)
    require(len(records)==len({r['parent'] for r in records})==6,'Invalid ancestry')
    for r in records:
        p = page_path.a.inventory()[r['task']]
        require(fingerprint(r['text'])==r['sha'],'Unbound parent')
        spec = page_revision.spec(p,'repair')
        yield p,spec,r


def challenge_set(prefix):
    for p,spec,r in cases():
        for variant in ('linear','parallel','actual'):
            src = r['text'] if variant=='actual' else p.program(variant)
            with TemporaryDirectory() as tmp:
                path = Path(tmp)/'target.sv'
                path.write_text(src)
                for role in ROLES:
                    g = Grader(p,prefix)
                    result = g.evaluate(path,role)
                    z = extra(prefix,src,role)
                    signature = [int(x['status']=='pass') for x in z]
                    allowed = [[1,0,1],[1,1,0]] if variant=='actual' else [[1,1,1]]
                    require(signature in allowed and result['reward']==int(variant!='actual'),
                            'Unconfirmed defect')
                    yield dict(parent=r['parent'],variant=variant,task=p.name,role=role,
                               source=v.sha(path),identity=v.api.digest(g.files),
                               spec=fingerprint(spec),checks=signature,
                               base=result['observation']['status'],reward=result['reward'],
                               evidence=v.api.digest(stable(result)))


def catalog():
    bank = iter(v.read(GATE))
    for p,spec,r in cases():
        identity = v.api.digest(Grader.identity())
        for k in ('linear','parallel','actual'):
            src = r['text'] if k=='actual' else p.program(k)
            for role in ROLES:
                g = next(bank)
                require((g['role'],g['task'],g['variant'],g['parent'],g['source'],g['identity'],
                         g['spec'],g['reward'])==(role,p.name,k,r['parent'],fingerprint(src),
                         identity,fingerprint(spec),int(k!='actual')),'Stale admission')
        fields = dict(task=p.name,origin='historical_failure',kind='page_acyclic',
                      parent=r['parent'],spec=fingerprint(spec),initial=r['sha'],verifier=identity)
        yield dict(fields,bank=v.sha(GATE),condition=v.api.digest(fields)),spec,p,r['text']
    require(next(bank,None) is None,'Unexpected controls')


def panel():
    rng = Random(4529)
    blocks = [s for s,*_ in catalog()]
    for i in range(5):
        for s in rng.sample(blocks,len(blocks)):
            yield dict(s,trial=f"trailer-{i}-{s['parent']}",arm='repaired_gate',
                       feedback='category',limits=asdict(v.Limits(2,False,actions=16,requests=16)))


def materialize(slot,root,prefix=None):
    require(slot in panel(),'Wrong recovery profile')
    s,spec,p,src = next(row for row in catalog() if row[0]['condition']==slot['condition'])
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for name,text in [('target.sv',src),('spec.md',spec)]:
        f = root/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(v.sha(f)==fingerprint(text),'Starter drift')
        files[name] = f
    return dict(task_id=p.name,deliverable='target.sv'),files,Grader(p,prefix),Grader.replay
