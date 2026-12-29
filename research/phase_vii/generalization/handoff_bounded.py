"""Check distinct full-file passes after reset against a separate legal structure."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_vi.assets import pin, require
from research.phase_vi.cones import yosys
from ..archive import save
from . import handoff as h, handoff_grade as g, handoff_sources as src, handoff_tool as tool, whole

DEPTH = 11


def compare(good, text):
    require(whole.permitted(text) and whole.permitted(good), 'Out of contract')
    with TemporaryDirectory() as tmp:
        for key, rtl in [('gold', good), ('impl', text)]:
            (Path(tmp)/(key+'.sv')).write_text(whole.ports.strip_comments(rtl))
        script = ('read_verilog -sv gold.sv; rename target gold; '
                  'read_verilog -sv impl.sv; rename target impl; '
                  'proc; opt; check -assert; miter -equiv -flatten gold impl pair; '
                  'hierarchy -top pair; opt; '
                  f'sat -seq {DEPTH} -set-at 1 in_rst 1 -prove trigger 0 -prove-skip 1 '
                  '-show in_d,in_rst,trigger pair')
        rc, log, seconds = yosys(tmp, script)
    outcome = 'unresolved'
    if rc == 0:
        if 'SAT proof finished - no model found: SUCCESS!' in log:
            outcome = 'bounded'
        if 'SAT proof finished - model found: FAIL!' in log:
            outcome = 'different'
    return dict(outcome=outcome, seconds=seconds, log=pin(log))


def designs(jobs):
    for t in h.tasks('blind'):
        if t['reverse'] == 0 and t['mask'] in (0, 3):
            yield ('fault' if t['mask'] else 'legal'), 'control', t['id'], t['draft']
    for job in jobs:
        for t, a, r in zip(h.tasks('blind'), job['result']['rows'], job['grade']['rows'], strict=True):
            if r['passed']:
                yield 'direct', job['run'], t['id'], g.unwrap(a['text'])
        for row, text in tool.decisions('full', job, True):
            if row['policy'] == 'pair' and row['picked']:
                yield 'selected', row['run'], row['id'], text


def sample(jobs):
    files = {}
    for role, name, identity, text in designs(jobs):
        obj, v = identity.split('/')[:2]
        key = (obj, int(v), pin(text))
        if key not in files:
            files[key] = (text, [])
        files[key][1].append([role, name, identity])
    for (obj, v, sha), (text, uses) in sorted(files.items()):
        design = src._DESIGNS[obj]
        gold = src._source(design, [gate.rule(v).alternative for gate in design.gates])
        yield dict(obj=obj, version=v, candidate=sha, reference=pin(gold), uses=uses,
                   depth=DEPTH, **compare(gold, text))


def audit(records, jobs, validate=False):
    if validate:
        for a, b in zip(records, sample(jobs), strict=True):
            require(all(a[k] == b[k] for k in b if k not in ('seconds', 'log')), 'Bounded check drift')
    uses = Counter()
    distinct = Counter()
    for r in records:
        for role, *_ in r['uses']:
            uses[role+'_'+r['outcome']] += 1
        for role in {x[0] for x in r['uses']}:
            distinct[role+'_'+r['outcome']] += 1
    require(uses['legal_bounded'] == 8 and uses['fault_different'] == 8, 'Missing bounded controls')
    return dict(jobs=len(records), depth=DEPTH, distinct=distinct, uses=uses,
                seconds=round(sum(r['seconds'] for r in records), 3))


if __name__ == '__main__':
    import json
    import gzip
    from .handoff_report import OUT
    with gzip.open(OUT/'full.ndjson.gz') as f:
        records = list(sample(list(map(json.loads, f))))
    print(audit(records, [], False))
    save(OUT/'bounded.ndjson.gz', records)
