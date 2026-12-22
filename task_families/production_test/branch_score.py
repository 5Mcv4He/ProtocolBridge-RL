"""Independent path checks and scalar cost oracle for observation-driven testing."""
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
from math import inf
from pathlib import Path

from research.phase_ii.audit import fingerprint, require
from . import adaptive, verify


def apply(model, fault, state, op):
    bits = []
    for pin in model.pins(op):
        state, bit = model.tick(fault, state, pin)
        if bit is not None:
            bits.append(bit)
    return state, tuple(bits)


@lru_cache(maxsize=128)
def minimum(job):
    """Minimize expected work directly on surviving hypotheses, without a joint graph."""
    m = job.base.model
    weights = dict(zip(job.hypotheses, job.weights, strict=True))

    @lru_cache(None)
    def cost(phase, remaining, devices):
        if len(devices) == 1 and m.complete(phase):
            return 0
        if not remaining:
            return inf
        fee = sum(weights[k] for k, _ in devices)
        best = inf
        for op in m.OPS:
            dest = m.advance(phase, op)
            if dest is None:
                continue
            groups = {}
            for k, s in devices:
                after, bits = apply(m, k, s, op)
                groups.setdefault(bits, []).append((k, after))
            value = fee + sum(cost(dest, remaining - 1, tuple(group)) for group in groups.values())
            best = min(best, value)
        return best

    return cost(0, job.base.limit, tuple((k, m.INITIAL) for k in job.hypotheses))


def classify(job, paths):
    # Compare until a read differs. Different actions (including STOP) before
    # that point require access to the unknown fault, even if traces differ later.
    model = job.base.model
    histories = []
    for k, path in zip(job.hypotheses, paths, strict=True):
        state = model.INITIAL
        rows = []
        for op in path:
            state, bits = apply(model, k, state, op)
            rows.append((op, bits))
        histories.append(rows)
    conflict = ambiguous = 0
    for x, y in combinations(histories, 2):
        for (a, before), (b, after) in zip(x, y):
            if a != b:
                conflict += 1
                break
            if before != after:
                break
        else:
            if len(x) != len(y):
                conflict += 1
            else:
                ambiguous += 1
    work = sum(n * len(row) for n, row in zip(job.weights, paths, strict=True))
    best = minimum(job)
    require(best < inf and (conflict or ambiguous or work >= best), 'Cost oracle failure')
    return dict(anticipating_pairs=conflict, indistinct_pairs=ambiguous, work=work, minimum=best)


class Grade(verify.Grade):
    def __init__(self, job, prefix=None):
        super().__init__(job, prefix)
        self.filename = 'policy.json'

    @classmethod
    def identity(cls):
        paths = (Path(__file__), Path(adaptive.__file__))
        root = Path(__file__).resolve().parents[2]
        return super().identity() | {str(f.relative_to(root)): sha256(f.read_bytes()).hexdigest()
                                     for f in paths}

    def evaluate(self, path, role):
        require(self.files == self.identity() and role in ('public', 'terminal', 'heldout'),
                'Unrecognized verifier or role')
        raw = path.read_bytes()
        info = dict(task_id=self.c.name, source_sha256=sha256(raw).hexdigest(), verifier=self.files,
                    evaluation_role=role, method='adaptive-test-v1')
        try:
            paths = self.c.parse(raw)
        except ValueError:
            return dict(info, reward=None, category='invalid_submission', verification_complete=False)
        facts = classify(self.c, paths)
        mat, rtl = verify.hardware(self.c.base.model, paths)
        result = verify.simulate(mat, rtl, self.prefix)
        require(path.read_bytes() == raw, 'Changed candidate')
        passed = (facts['anticipating_pairs'] == facts['indistinct_pairs'] == 0 and
                  facts['work'] == facts['minimum'])
        return dict(info, reward=int(passed), category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed, coverage=facts, observation=result,
                    vectors=fingerprint(mat[1]), bench=fingerprint(mat[0]), emitted=fingerprint(rtl))
