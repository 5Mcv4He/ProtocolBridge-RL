"""Closed-format interface aid. Only public text is consumed by normalize()."""
from collections import Counter, defaultdict
import json
import re

from research.phase_vi.assets import require, pin
from . import reorder, two_fields
from .qualification import files

PATTERN = re.compile(
    r'(\w+): (\w+) is an unsigned 6-bit slot index\. First included slot: (\d+)\. '
    r'(Last included slot|First excluded slot after the window): (\d+)\.', re.ASCII)


def normalize(prompt):
    """Align clauses to the two assignments and express both ends as first excluded."""
    suffix = reorder.instruction()
    require(prompt.endswith(suffix), 'Unknown task')
    rtl, sep, desc = prompt.removesuffix(suffix).partition('endmodule\n')
    require(sep and len(desc.splitlines()) == 2, 'Expected a single two-clause problem')
    clauses = {}
    for line in desc.splitlines():
        match = PATTERN.fullmatch(line)
        require(match, 'Unrecognized specification')
        gate, index, lo, label, end = match.groups()
        stop = int(end) + (label == 'Last included slot')
        require(0 <= int(lo) < stop <= 64, 'Unsigned interval out of range')
        assign = list(re.finditer(r'^assign ' + re.escape(gate) + r' = (.*);$', rtl, re.M))
        require(gate not in clauses and len(assign) == 1, 'Ambiguous assignment')
        require(assign[0][1] == f'{index} == {lo}', 'Unsupported draft')
        clauses[gate] = (assign[0].start(), line.split('. ')[0] +
                         f'. First included slot: {lo}. First excluded slot after the window: {stop}.')
    return rtl + sep + '\n'.join(s for _, s in sorted(clauses.values())) + suffix


def replay(tasks, runs, holdout):
    """Exact cache reuse within one adapter. No inference or selection by outcome."""
    cache = {t['prompt']: i for i, t in enumerate(tasks)}
    require(len(cache) == len(tasks), 'Ambiguous cache')
    aligned = [cache[normalize(t['prompt'])] for t in tasks]
    require(len({r['run'] for r in runs}) == len(runs) == 4, 'Missing or repeated fit')
    result = Counter()
    for run in runs:
        groups = defaultdict(list)
        grades = run['grade']['rows']
        for i, (t, y, g) in enumerate(zip(tasks, run['result']['rows'], grades, strict=True)):
            require(t['id'] == y['id'] == g['id'] and pin(y['text'].strip()) == g['source'],
                    'Answer mismatch')
            j = aligned[i]
            def identity(row):
                parts = row['id'].split('/')
                return parts[:2] if holdout else parts[1:]
            obj, v = identity(t)
            require(identity(tasks[j]) == [obj, v] and tasks[j]['starter'] == t['starter'],
                    'Contract or input changed')
            raw = g['category'] == 'pass'
            fixed = grades[j]['category'] == 'pass'
            result.update(n=1, before=raw, after=fixed, changed=i != j,
                          won=fixed and not raw, lost=raw and not fixed)
            groups[obj].append((raw, fixed))
        for pairs in groups.values():
            result.update(blocks=1, all_before=all(a for a, b in pairs),
                          all_after=all(b for a, b in pairs))
        result.update(distinct_answers_consulted=len(set(aligned)))
    return dict(result)


def report():
    return {key: replay((two_fields if new else reorder).data()['test'], files(key), new)
            for new, keys in [(False, ('reorder', 'vary')), (True, ('different', 'revised'))]
            for key in keys}


if __name__ == '__main__':
    print(json.dumps(report(), indent=2, sort_keys=True))
