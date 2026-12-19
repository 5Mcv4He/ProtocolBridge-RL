"""Diagnosis from binary pulse-test signatures, with fresh HDL runs for every grade."""
from itertools import product
import json
from pathlib import Path
from research.phase_ii import challenge, intervention as v
from research.phase_ii.audit import require
from . import design, score, verify

GOALS = {'detect':1,'isolate':4,'minimum':3}


def spec(p, goal):
    mapping = '3-i' if p.reverse else 'i'
    need = ('Detect all five defects. Each defect must fail at least one case.'
            if goal=='detect' else
            'Identify all six possible devices (correct plus five defects). Each must have a '
            'different vector of per-case pass/fail bits. Two failures on different signals '
            'in the same case do not distinguish two devices.')
    return f"""Design production tests for a 32-bit command to byte-bus adapter.
{need}
Replace tests.json with a JSON array of 1 to {GOALS[goal]} distinct cases. Each case
is [write, mask, move, wait], four integers. mask is 1..15. Other fields
are 0 or 1. Each case begins at reset, then requests one word at an aligned
address. For i=0,1,2,3 visit lane i if mask bit i is one. Use address base+
({mapping}). write=1 sends the corresponding byte. A read assembles distinct
nonzero bytes into their original positions, leaving unselected bytes zero.
Each byte uses one setup cycle then access cycles until ready. wait=1
inserts one not-ready access per byte. move=1 changes the idle upstream
address immediately after command acceptance. All transactions succeed.
Any incorrect bus pin, wait duration or word response fails that case.
The five possible defects are:
* Using the live upstream address through each access instead of the saved one.
* Finishing an access even when not ready.
* Putting every returned byte into lane zero.
* Inverting the error flag on every completed access.
* Both the live-address and premature-access faults together.
Only the pass/fail vector is available to a production tester. Tests use
different aligned bases and payloads across evaluation runs. No fault is
injected into the correct control. Submit tests.json explicitly.
"""


def cases():
    return product(range(2),range(1,16),range(2),range(2))


def parse(text,goal):
    try:
        rows = json.loads(text)
    except (ValueError,RecursionError):
        return None
    if not isinstance(rows,list) or not 1<=len(rows)<=GOALS[goal]:
        return None
    valid = set(cases())
    if any(not isinstance(row,list) or len(row)!=4 or any(type(v) is not int for v in row)
           or tuple(row) not in valid for row in rows):
        return None
    return rows if len(set(map(tuple,rows)))==len(rows) else None


def analytic(case):
    wr,mask,move,wait = case
    return (move,wait,int(not wr and mask>1),1,int(move or wait))


def bench(p,case,role):
    wr,mask,move,wait = case
    base = {'public':0,'terminal':128,'heldout':252}[role]
    data = 0x59c72b31 ^ base
    noise = (0,0,0,base ^ (move*4),0,0)
    idle = (0,)*8
    steps = [((1,0,0,0,0,0,0,0,0),idle)]
    issue = (0,1,wr,base,data,mask,0,0,0)
    result = 0
    for i in range(4):
        if (mask >> i) & 1:
            lane = i ^ (3 if p.reverse else 0)
            signals = (wr,base+lane,(data>>(8*i)) & 255 if wr else 0,0,0,0)
            steps.append((issue,(1,0)+signals))
            steps.extend([(noise+(0,0,0),(1,1)+signals)]*(1+wait))
            value = 1+((base+i)%251)
            issue = noise+(1,0,value)
            if not wr:
                result += value << (i*8)
    steps.extend([(issue,(0,0,0,0,0,1,0,result)),(noise+(0,0,0),idle)])
    sizes = (1,1,1,8,32,4,1,1,8,1,1,1,8,8,1,1,32)
    lines = [''.join(format(x,f'0{n}b') for x,n in zip(a+b,sizes,strict=True)) for a,b in steps]
    tb = Path(__file__).with_name('monitor.sv').read_text().replace('N_ROWS',str(len(lines)))
    return tb,'\n'.join(lines)+'\n',len(lines)


def probe(p,case,role,prefix):
    events = []
    for label in design.LEGAL+design.FAULTS:
        obs = challenge.simulate(prefix,bench(p,case,role),p.program(label))
        require(obs['status'] in ('counterexample','pass'),'Invalid simulation')
        events.append(obs)
    hits = tuple(int(r['status']=='counterexample') for r in events)
    require(hits[:2]==(0,0) and hits[2:]==analytic(case),'Independent signature disagreement')
    return events


def sufficient(rows,goal):
    columns = set(zip(*rows,strict=True))
    return (0,)*len(rows) not in columns and (goal=='detect' or len(columns)==5)


class Grader:
    def __init__(self,p,goal,prefix=None):
        self.p,self.goal,self.prefix = p,goal,prefix
        self.files = self.identity()

    @staticmethod
    def identity():
        return {**verify.Grader.identity(), 'task_families/byte_walk/patterns.py':v.sha(Path(__file__))}

    def evaluate(self,path,role):
        require(self.files==self.identity() and role in ('public','terminal','heldout'),'Wrong judge')
        cases = parse(path.read_text(),self.goal)
        base = dict(task_id=self.p.name,evaluation_role=role,source_sha256=v.sha(path),
                    verifier=self.files,goal=self.goal)
        if cases is None:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        trials = [probe(self.p,c,role,self.prefix) for c in cases]
        actual = [[int(r['status']=='counterexample') for r in events[2:]] for events in trials]
        ok = sufficient(actual,self.goal)
        return dict(base,reward=int(ok),category='pass' if ok else 'insufficient_detection',
                    verification_complete=ok,signatures=actual)

    def grade(self,path,dest,role):
        dest.mkdir()
        src = dest/'tests.json'
        src.write_bytes(path.read_bytes())
        result = self.evaluate(src,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        result = self.evaluate(dest/'tests.json',role)
        require(result==v.read(dest/'result.json') and result['source_sha256']==h,'Pattern replay drift')
        return result
