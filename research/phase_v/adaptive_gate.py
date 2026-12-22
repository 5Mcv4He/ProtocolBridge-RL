"""Qualify branch decisions and measure the value of stopping versus changing commands."""
from argparse import ArgumentParser
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint, require
from research.phase_iv6.coverage import freeze
from research.phase_iii.challenges import observation
from task_families.production_test import adaptive as design, design as production
from task_families.production_test.branch_score import Grade, classify, minimum
from task_families.production_test.verify import hardware, challenge
from . import production_gate

encode = production.encode


def examples():
    # Collapse two distinct fault lanes onto one, keeping the clean lane intact.
    for model in production.TARGETS:
        cases = [a for a in design.objects() if a.base.model is model]
        words = sorted({path for a in cases for table in design.frontier(a.base).values()
                        for path in table})
        mat, rtl = hardware(model, words)
        meta = dict(task=model.NAME, programs=len(words), length=mat[2], bench=fingerprint(mat[0]),
                    vectors=fingerprint(mat[1]))
        yield dict(meta, source=fingerprint(rtl), control='paths',
                   expect=dict(status='pass', observations=mat[2])), mat, rtl
        # Only challenge pairs that the selected task actually requires to be distinct.
        faults = {tuple(pair) for p in cases for pair in combinations(design.indices(p.base)[1:], 2)}
        n = len(model.FAULTS)
        for i, j in sorted(faults):
            old = f'device #({i}) d{i}('
            require(rtl.count(old) == 1, 'Changed device bank')
            damaged = rtl.replace(old, f'device #({j}) d{i}(')
            for at, line in enumerate(mat[1].splitlines()):
                pins = line[-n:]
                if pins[-1-i] != pins[-1-j]:
                    expected = dict(status='counterexample', index=at, check='pins', expected=pins,
                                    actual=format(int(pins, 2) ^ (1 << i), f'0{n}b'))
                    yield dict(meta, source=fingerprint(damaged), control=f'collapse-{i}-{j}',
                               expect=expected), mat, damaged
                    break
            else:
                raise ValueError('Unobserved distinction')


def audit(opened, industrial, prefix=None, replay=False):
    production_gate.audit(opened, industrial, prefix, replay, examples)


def opened(prefix):
    for meta, mat, rtl in examples():
        result = challenge.simulate(prefix, mat, rtl)
        require(observation(result) == meta['expect'], 'Wrong hardware observation')
        yield dict(meta, **result)


@lru_cache(maxsize=16)
def early_stop(c):
    # Any single shared stream that diagnoses every device must be a shortest
    # fixed program: its maximum path is bounded by the fixed optimum.
    tables = set()
    indices = design.indices(c)
    for word in production_gate.answers(c):
        state = design.search.initial(c.model)
        traces = {i: () for i in indices}
        stop = {}
        for n, op in enumerate(word, 1):
            state, rows = design.search.step(c.model, state, op)
            for i in indices:
                traces[i] += tuple(row[i] for row in rows)
            if c.model.complete(state[0]):
                for i in indices:
                    if all(i == j or traces[i] != traces[j] for j in indices):
                        stop.setdefault(i, word[:n])
        tables.add(tuple(stop[i] for i in indices))
    return sorted(tables)


def stopping(job):
    return min(early_stop(job.base), key=lambda x: design.total(job.weights, map(len, x)))


def witness(job):
    return design.frontier(job.base)[job.optima()[1][0]]


def report():
    for a, b in design.pairs():
        c = a.base
        choices = design.frontier(c)
        lots = [design.Lot(c, k) for k in a.hypotheses]
        for p in lots:
            require(p.optima()[0] == minimum(p), 'Independent minimum disagrees')
        common = set.intersection(*(set(p.optima()[1]) for p in lots))
        disjoint = set(a.optima()[1]).isdisjoint(b.optima()[1])
        for p in (a, b):
            for costs, table in choices.items():
                facts = classify(p, p.parse(encode(table).encode()))
                require(not facts['anticipating_pairs'] and not facts['indistinct_pairs'] and
                        facts['work'] == design.total(p.weights, costs), 'Infeasible witness')
            fixed = c.limit * sum(p.weights)
            facts = classify(p, stopping(p))
            require(facts['anticipating_pairs'] == facts['indistinct_pairs'] == 0 and
                    fixed >= facts['work'] >= minimum(p), 'Invalid stop-only policy')
            yield dict(task=p.name, parent=c.name, family=p.family, admitted_pair=disjoint,
                       common_to_all=bool(common), tested_lots=len(lots), frequent=p.frequent,
                       fixed=fixed, stop_only=facts['work'], adaptive=minimum(p),
                       optimum_vectors=list(map(list, p.optima()[1])), frontier_size=len(choices),
                       policy=fingerprint(encode(witness(p))), fixed_starter=fingerprint(p.source('fixed')))


def challenges(p, other):
    yield 'optimal', encode(witness(p)), 1
    yield 'swapped', encode(witness(other)), 0
    yield 'stop_only', encode(stopping(p)), int(classify(p, stopping(p))['work'] == minimum(p))
    yield 'fixed', p.source('fixed'), 0
    yield 'blank', p.source('blank'), None
    m = p.base.model
    idle = 'N' if m is production.retention else 'UR'
    inert = [(idle,)] * len(p.hypotheses)
    yield 'indistinct', encode(inert), 0
    yield 'early_exit', encode(inert[:-1] + [(idle, idle)]), 0
    yield 'prescient', encode(inert[:-1] + [(m.OPS[0],)]), 0


def controls(prefix):
    with TemporaryDirectory() as td:
        path = Path(td) / 'policy.json'
        for a, b in design.pairs():
            if not set(a.optima()[1]).isdisjoint(b.optima()[1]):
                continue
            for p, other in ((a, b), (b, a)):
                grade = Grade(p, prefix)
                for name, text, expected in challenges(p, other):
                    path.write_bytes(text.encode())
                    r = grade.evaluate(path, 'terminal')
                    require(r['reward'] == expected, 'Bad policy grade')
                    facts = r.get('coverage', {})
                    if name in ('swapped', 'fixed'):
                        require(facts['work'] > facts['minimum'] and
                                facts['anticipating_pairs'] == facts['indistinct_pairs'] == 0,
                                'Reject only for cost')
                    if name in ('early_exit', 'prescient'):
                        require(facts['anticipating_pairs'] > 0, 'Missed anticipatory choice')
                    if name == 'indistinct':
                        require(facts['indistinct_pairs'] > 0 and not facts['anticipating_pairs'],
                                'Missed ambiguous leaf')
                    yield dict(task=p.name, control=name, source=r['source_sha256'],
                               reward=expected, coverage=facts)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out', type=Path)
    cli.add_argument('--prefix', type=Path, required=True)
    args = cli.parse_args()
    args.out.mkdir()
    for k, rows in [('costs', report()), ('open', opened(args.prefix)), ('controls', controls(args.prefix))]:
        print(k, freeze(args.out / (k + '.jsonl'), rows))
