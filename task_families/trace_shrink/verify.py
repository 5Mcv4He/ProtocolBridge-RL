"""Role-specific state simulation and independent validation of deletion optima."""
from pathlib import Path
from task_families.lin_sequence import session
from research.phase_ii import intervention as v
from .contract import require,fingerprint
from . import contract as ct


def identity(task):
    return dict(verifier=v.sha(Path(__file__)),contract=v.sha(Path(ct.__file__)),
                original=session.identity(task.case),source=fingerprint(task.raw))


def observe(t,idx,role,prefix):
    seq = t.sequence(idx)
    obs = session.sim.execute(t.case,seq,role,prefix)
    # A capture can have a different optimum than the unconstrained problem.
    require(obs['steps']==len(seq) and (obs['distinct']==3)==all(t.domain[idx]),
            'Waveform and objective disagree')
    obs['unrestricted'] = obs.pop('cause')
    obs['cause'] = t.result(idx)
    return obs


def census(t,prefix):
    n = total = 0
    seconds = 0.0
    receipts = []
    shortest = []
    for idx in t.domain:
        z = observe(t,idx,'terminal',prefix)
        n += 1
        total += z['steps']
        seconds += z['simulation_s']+z['compile_s']
        if z['distinct']==3:
            shortest.append(len(idx))
        receipts.append([idx,z['dump'],z['distinct'],z['bench']])
    require(min(shortest)==t.minimum and n==2**len(t.commands)-1,'Unverified optimum')
    return dict(task=t.name,parent=fingerprint(t.raw),verifier=v.api.digest(identity(t)),
                schedules=n,cycles=total,separating=len(shortest),minimum=min(shortest),
                optimal=shortest.count(t.minimum),digest=v.api.digest(receipts),seconds=seconds)


class Grader(session.Grader):
    def __init__(self,task,prefix=None):
        self.task,self.prefix = task,prefix
        self.binding = identity(task)

    def evaluate(self,path,role):
        t = self.task
        require(role in ('public','terminal','heldout') and identity(t)==self.binding,
                'Verifier drift')
        info = dict(task_id=t.name,evaluation_role=role,source_sha256=v.sha(path),
                    verifier=v.api.digest(self.binding))
        idx = t.parse(path.read_bytes())
        if not idx:
            return dict(info,reward=None,category='invalid_submission',verification_complete=False)
        obs = observe(t,idx,role,self.prefix)
        require(v.sha(path)==info['source_sha256'],'Input changed')
        ok = obs['cause']=='pass'
        return dict(info,category='pass' if ok else 'insufficient_detection',reward=int(ok),
                    evidence_sha256=obs['dump'],checked=len(idx),observation=obs,
                    verification_complete=True)

    def grade(self,path,dest,role):
        dest.mkdir()
        f = dest/'keep.json'
        f.write_bytes(path.read_bytes())
        row = self.evaluate(f,role)
        v.save(dest/'result.json',row)
        return row

    def replay(self,dest,role,h):
        record = v.read(dest/'result.json')
        require(record['source_sha256']==h and session.verify.stable(record)==
                session.verify.stable(self.evaluate(dest/'keep.json',role)),'Replay drift')
        return record
