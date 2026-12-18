"""Submission and role separation for shortest diagnostic traces."""
from pathlib import Path
from research.phase_ii import intervention as v
from . import catalog, sim
from .catalog import json, fingerprint, require, verify


def identity(case):
    return dict(files={p.name:v.sha(p) for p in Path(__file__).parent.glob('*.py')},
                core=verify.identity(),inputs=[fingerprint(d.source) for d in case.devices[1:]],
                spec=fingerprint(case.spec()))


class Grader:
    def __init__(self,case,prefix=None):
        self.case = case
        self.prefix = prefix
        self.binding = identity(case)

    def evaluate(self,path,role):
        case = self.case
        require(identity(case)==self.binding and role in ('public','terminal','heldout'),
                'Changed verifier or role')
        base = dict(task_id=case.name,evaluation_role=role,source_sha256=v.sha(path),
                    method='lin-sequence-v1',verifier=v.api.digest(self.binding))
        seq = case.parse(path.read_bytes())
        if seq is None:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        obs = sim.execute(case,seq,role,self.prefix)
        ok = obs['cause']=='pass'
        return dict(base,reward=int(ok),category='pass' if ok else 'insufficient_detection',
                    checked=obs['steps'],verification_complete=True,observation=obs,
                    evidence_sha256=obs['dump'])

    def grade(self,path,dest,role):
        dest.mkdir()
        f = dest/'events.json'
        f.write_bytes(path.read_bytes())
        result = self.evaluate(f,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        result = v.read(dest/'result.json')
        require(result['source_sha256']==h and verify.stable(result)==verify.stable(
                self.evaluate(dest/'events.json',role)),'Replay drift')
        return result


def probes(case):
    example = list(catalog.search(case.devices))
    for label,seq in [('positive',example),('prefix',example[:-1]),('long',example+[example[-1]]),
                      ('invalid',example+['undeclared'])]:
        yield label,json.dumps(seq)+'\n'


def materialize(case,root,prefix=None):
    root.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,text in [('spec.md',case.spec()),('events.json',case.start())]:
        path = root/name
        if not path.exists():
            path.write_bytes(text.encode())
        require(v.sha(path)==fingerprint(text),'Changed initial file')
        files[name] = path
    return (dict(task_id=case.name,deliverable='events.json'),files,Grader(case,prefix),
            Grader.replay)
