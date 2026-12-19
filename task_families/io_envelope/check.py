"""Judge by satisfying the endpoint inequalities and testing for tight witnesses."""
from itertools import product
from pathlib import Path
from task_families.io_timing_v1 import jobs
from research.phase_ii import intervention as v
from research.phase_ii.audit import require
from . import design


def margins(contract,candidate,role):
    result = {}
    for i,k in enumerate('abyz'):
        small,large = candidate[k]
        pairs = []
        for mode in contract.modes:
            p = mode[i]
            def span(low,high):
                if role=='terminal':
                    return (low,(low+high)//2,high)
                if role=='heldout':
                    return (high,(low+3*high)//4,(high+3*low)//4,low)
                return (low,high)
            for edge,wire in product(span(p.early,p.late),span(p.shortest,p.longest)):
                if k in 'ab':
                    for q in span(p.first,p.second):
                        arrival = edge+q+wire
                        pairs.append((arrival-small,large-arrival))
                else:
                    # Launch bounds implied by the submitted constraints.
                    early,late = -small,10000-large
                    pairs.append((early+wire-(edge+p.first),10000+edge-p.second-(late+wire)))
        result[k] = [min(part) for part in zip(*pairs,strict=True)]
    return result


def identity():
    files = [Path(x) for x in (__file__,design.__file__,jobs.__file__)]
    return {str(p.relative_to(files[0].parents[2])):v.sha(p) for p in files}


class Grader:
    def __init__(self,p):
        self.c,self.files = p,identity()

    def evaluate(self,path,role):
        require(self.files==identity() and role in ('public','terminal','heldout'),'Identity drift')
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=v.sha(path),
                    method='external-envelope-1',verifier=self.files)
        raw = path.read_bytes()
        try:
            data = jobs.parse(raw)
        except (ValueError,RecursionError):
            return dict(base,reward=None,verification_complete=False,category='invalid_submission')
        delta = margins(self.c,data,role)
        ok = all(m==[0,0] for m in delta.values())
        require(ok==(data==self.c.limits()),'Inconsistent corner oracle')
        return dict(base,reward=int(ok),verification_complete=ok,
                    category='pass' if ok else 'transition_mismatch',
                    sdc=v.api.digest(jobs.render(raw).decode()),margins=delta)

    def grade(self,src,out,role):
        out.mkdir()
        f = out/'constraints.json'
        f.write_bytes(src.read_bytes())
        result = self.evaluate(f,role)
        v.save(out/'result.json',result)
        return result

    def replay(self,out,role,h):
        observed = self.evaluate(out/'constraints.json',role)
        require(observed==v.read(out/'result.json') and observed['source_sha256']==h,
                'Changed timing evidence')
        return observed
