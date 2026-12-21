"""Recompute every submitted pattern against every single fault, without a solution key."""
from pathlib import Path
import json,re
from research.phase_ii.audit import require
from research.phase_ii import intervention as v
from . import design


def parse(job,data):
    require(len(data)<=1024 and data.isascii(),'Trace extent')
    try:
        patterns = json.loads(data)
    except RecursionError as exc:
        raise ValueError('Trace shape') from exc
    require(type(patterns)==list and 0<len(patterns)<=job.limit and
            all(type(x)==str and len(x)==len(job.c.pins) and re.fullmatch('[01]+',x)
                for x in patterns) and len(set(patterns))==len(patterns),'Invalid patterns')
    return patterns


def unresolved(job,patterns):
    c = job.c
    table = design.dictionary(c)
    responses = {f:tuple(c.read(x,f) for x in patterns) for f in table}
    return [(design.label(f),design.label(g)) for f,g in design.combinations(table,2)
            if (job.fault=='all' or job.fault in (f,g)) and table[f]!=table[g]
            and responses[f]==responses[g]]


class Grade:
    def __init__(self,c,prefix=None):
        self.c = c
        self.files = self.identity()

    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        return {str(p.relative_to(root)):v.sha(p) for p in
                (Path(__file__),Path(design.__file__),Path(design.pin.__file__))}

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.identity()==self.files,'Verifier drift')
        base = dict(task_id=self.c.name,evaluation_role=role,method='fault-separation-1',
                    source_sha256=v.sha(path),verifier=self.files)
        try:
            pats = parse(self.c,path.read_bytes())
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        aliases = unresolved(self.c,pats)
        return dict(base,reward=int(not aliases),category='insufficient_detection' if aliases else 'pass',
                    verification_complete=not aliases,unresolved=aliases)

    def grade(self,path,dest,role):
        dest.mkdir()
        saved = dest/'stimulus.json'
        saved.write_bytes(path.read_bytes())
        result = self.evaluate(saved,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and r==self.evaluate(dest/'stimulus.json',role),'Replay drift')
        return r
