"""Freeze the program. A tester may stop, but can never replace its next instruction."""
from dataclasses import dataclass
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint,require
from . import adaptive, branch_score, search, verify

STARTS = ('full',)


@dataclass(frozen=True)
class Stops:
    lot: adaptive.Lot
    assisted: bool

    @property
    def family(self):
        return self.lot.family

    @property
    def name(self):
        return self.lot.base.name+'_stops_v1'

    @property
    def program(self):
        return self.lot.parse(self.lot.source('fixed').encode())[0]

    def source(self,origin):
        require(origin=='full','Unsupported start')
        return json.dumps([len(self.program)]*len(self.lot.hypotheses))+'\n'

    def spec(self):
        guide = ''
        if self.assisted:
            guide = ('\nRecorded read bits grouped by instruction in the same hypothesis order. '
                     'An empty list means no read.\n'+json.dumps(logs(self))+'\n')
        return f"""Design early stopping for a fixed hardware test. Deliver stops.json.
{self.lot.base.model.TEXT}

Run this exact program from reset on each device: {json.dumps(self.program)}.
Exactly one of these hypotheses holds, in row order: {', '.join(self.lot.hypotheses)}.
Clean means no fault. Observe the entire read history through each instruction.
Do not count individual clock cycles or read bits as separate instructions.
For each hypothesis report the FIRST completed instruction after which
(1) no other listed hypothesis has the same read history AND
(2) the controller permits termination. All rows use the same program until stop.
No new instructions, restarts or reordering. Index the first instruction as 1.
Submit one ASCII JSON array of integers in row order, one stop per hypothesis,
from 1 through {len(self.program)} inclusive. File limit 128 bytes.
{guide}"""

    def parse(self,raw):
        require(raw.isascii() and 0<len(raw)<=128,'Size or character set')
        answer = json.loads(raw)
        require(type(answer) is list and len(answer)==len(self.lot.hypotheses)
                and all(type(n) is int and 1<=n<=len(self.program) for n in answer),'Bad stops')
        return tuple(answer)


def objects():
    # Changing lot frequency cannot change an earliest stopping time.
    seen = set()
    for lot in adaptive.objects():
        if lot.base.name not in seen:
            seen.add(lot.base.name)
            for assisted in (False,True):
                yield Stops(lot,assisted)


def logs(job):
    model = job.lot.base.model
    out = []
    for fault in job.lot.hypotheses:
        state = model.INITIAL
        row = []
        for op in job.program:
            state,bits = branch_score.apply(model,fault,state,op)
            row.append(bits)
        out.append(tuple(row))
    return tuple(out)


def oracle(job):
    """Run the product automaton. Refine diagnostic classes after every operation."""
    m = job.lot.base.model
    state = search.initial(m)
    groups = [adaptive.indices(job.lot.base)]
    times = {}
    for i,op in enumerate(job.program,1):
        state,observations = search.step(m,state,op)
        pending = []
        for group in groups:
            bins = {}
            for lane in group:
                bins.setdefault(tuple(row[lane] for row in observations),[]).append(lane)
            for subset in bins.values():
                if len(subset)==1 and m.complete(state[0]):
                    times[subset[0]] = i
                else:
                    pending.append(subset)
        groups = pending
    require(not groups,'Unidentifiable hypothesis')
    return tuple(times[k] for k in adaptive.indices(job.lot.base))


def independent(job):
    """Last pairwise collision, then first legal power state. No graph search."""
    rows = logs(job)
    allowed = []
    phase = 0
    for t,op in enumerate(job.program,1):
        phase = job.lot.base.model.advance(phase,op)
        if job.lot.base.model.complete(phase):
            allowed.append(t)
    return tuple(next(t for t in allowed if sum(other[:t]==row[:t] for other in rows)==1)
                 for row in rows)


class Grade(verify.Grade):
    def __init__(self,job,prefix=None):
        super().__init__(job,prefix)
        self.filename = 'stops.json'

    @classmethod
    def identity(cls):
        path = Path(__file__).resolve()
        return branch_score.Grade.identity() | {str(path.relative_to(path.parents[2])):
                                                fingerprint(path.read_text())}

    def evaluate(self,path,role):
        require(self.files==self.identity() and role in ('public','terminal','heldout'),'Verifier drift')
        raw = path.read_bytes()
        meta = dict(task_id=self.c.name,source_sha256=verify.sha256(raw).hexdigest(),verifier=self.files,
                    evaluation_role=role,method='stop-prefix-v1')
        try:
            answer = self.c.parse(raw)
        except ValueError:
            return dict(meta,reward=None,category='invalid_submission',verification_complete=False)
        expected = oracle(self.c)
        require(expected==independent(self.c),'Prefix oracle disagreement')
        mat,rtl = verify.hardware(self.c.lot.base.model,[self.c.program[:i] for i in answer])
        obs = verify.simulate(mat,rtl,self.prefix)
        require(raw==path.read_bytes(),'Changed candidate')
        passed = answer==expected
        return dict(meta,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,observation=obs,vectors=fingerprint(mat[1]),
                    bench=fingerprint(mat[0]),emitted=fingerprint(rtl))
