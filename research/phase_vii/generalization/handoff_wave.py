"""Deterministic industrial cross-check sample of distinct measured RTL files."""
from collections import Counter
from research.phase_vi.assets import pin, require
from . import handoff as h, handoff_grade as grade, handoff_plan as plan
from . import pins, whole, handoff_sources as sources


def candidates(by_name):
    for name, r in by_name.items():
        panel, mode, _ = plan.STUDIES[name.split('-')[0]]
        if panel not in ('blind', 'camouflage'):
            continue
        for t, y, s in zip(h.tasks(panel), r['result']['rows'], r['grade']['rows'], strict=True):
            if s['category'] not in ('pass', 'mismatch'):
                continue
            text = grade.revision(t, grade.unwrap(y['text']), mode)
            require(pin(text) == s['module'], 'Changed module')
            src = whole.ports.strip_comments(text)
            label = ('full' if mode == 'full' else 'edit') + ('-pass' if s['passed'] else '-fail')
            priority = (not t['mask'], s['unchanged'], -t['mask'].bit_count(), s['module'], name, t['id'])
            yield priority, t['obj'], label, name, s, src


def sample(by_name):
    chosen, seen = set(), set()
    for _, obj, label, name, score, src in sorted(candidates(by_name)):
        if (obj, label) in chosen or pin(src) in seen:
            continue
        chosen.add((obj, label))
        seen.add(pin(src))
        seed = sources._SEEDS[0]
        seq = sources._stimulus(obj, seed)
        tb = pins.BENCH.replace('N', str(len(seq))).replace('module tb;', 'module monitor;')
        tb = tb.replace('"vec.hex"', '"input.mem"').replace('Y %b', 'READ %b')
        mem = ''.join(f'{r*65536+d:05x}\n' for r, d in seq)
        values = pins.simulate(src, seq)[0]
        version = int(score['id'].split('/')[1])
        errors = sum(a != b for a, b in zip(values, sources._truth(obj, version, seed), strict=True))
        require(errors == score['errors'][0], 'Independent replay drift')
        yield dict(object=obj, label=label, response=score['module'], source=pin(src),
                   id=score['id'], run=name, vectors=pin(mem), bench=pin(tb), edges=len(seq),
                   errors=errors, open=pin(str([format(v, '016b') for v in values]))), src, tb, mem


def audit(by_name, vcs, simulate):
    require(bool(vcs) and len(set(r['source'] for r in vcs)) == len(vcs), 'Repeated industrial sample')
    if simulate:
        for (meta, *_), row in zip(sample(by_name), vcs, strict=True):
            require(all(row[k] == v for k, v in meta.items()), 'Different industrial sample')
    return dict(roles=Counter(x['label'] for x in vcs), files=len(vcs),
                objects=Counter(x['object'] for x in vcs), clocks=sum(x['edges'] for x in vcs),
                agree=sum(r['industrial'] == r['open'] for r in vcs),
                build_s=round(sum(r['build_s'] for r in vcs), 4),
                simulation_s=round(sum(r['simulation_s'] for r in vcs), 4))
