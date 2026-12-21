"""Verify measured connectivity and solve the four-pin cover by residual bitmask."""
from pathlib import Path
from functools import lru_cache
import json
from research.phase_ii import intervention as v
from research.phase_ii.audit import require
from . import design


def optimum(parts,count):
    @lru_cache(None)
    def best(todo,left):
        if not todo:
            return 0
        if not left:
            return float('inf')
        options = []
        for _,(pins,cost,reg,path,control,passes),case in parts:
            mask = sum(1<<n for n in pins)
            if reg or not path*control*passes or mask&todo!=mask:
                continue
            options.append(cost+best(todo^mask,left-1))
        return min(options,default=float('inf'))
    return best(15,count)


def check(c,data):
    require(len(data)<=1024 and data.isascii(),'Manifest extent')
    try:
        a = json.loads(data)
    except RecursionError as exc:
        raise ValueError('Manifest depth') from exc
    parts = c.parts()
    require(type(a)==list and a,'Missing manifest')
    if c.goal=='diagnose':
        require(len(a)==len(parts) and all(x in design.CODES.values() for x in a),'Audit format')
        def label(row):
            pins,cost,state,comb,control,passed = row
            if state:
                return 'storage' if control else 'both'
            return 'disconnected' if not control else 'ok' if passed else 'logic'
        return a==[label(r) for _,r,z in parts]
    require(all(type(i)==int and 0<=i<len(parts) for i in a) and len(set(a))==len(a),'Block IDs')
    count = 2 if c.goal=='separate' else 4
    cost = 0
    assigned = []
    for j in a:
        pins,n,reg,path,control,passes = parts[j][1]
        if reg or not path*control*passes:
            return False
        assigned.extend(pins)
        cost += n
    return len(a)<=count and sorted(assigned)==list(range(4)) and cost==optimum(parts,count)


class Grade:
    def __init__(self,c,prefix=None):
        self.c = c
        self.files = self.identity()

    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        return {str(p.relative_to(root)):v.sha(p) for p in
                (Path(__file__),Path(design.__file__),Path(design.cells.__file__),design.OPEN,design.DC)}

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.identity()==self.files,'Audit drift')
        base = dict(task_id=self.c.name,evaluation_role=role,method='mapped-report-1',
                    source_sha256=v.sha(path),verifier=self.files)
        try:
            passed = check(self.c,path.read_bytes())
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        return dict(base,reward=int(passed),category='pass' if passed else 'transition_mismatch',
                    verification_complete=passed)

    def grade(self,path,dest,role):
        dest.mkdir()
        saved = dest/'partition.json'
        saved.write_bytes(path.read_bytes())
        result = self.evaluate(saved,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and r==self.evaluate(dest/'partition.json',role),'Audit drift')
        return r
