"""Vary instruction order while locking examples, labels, fault types and counts."""
from collections import Counter
import re

from research.phase_vi.assets import require, pin
from . import handoff as h, handoff_training as tr


def generate():
    raw, _ = tr.generate(metadata=True, balanced=True)
    data = dict(linked=[], crossed=[])
    for i in range(8):
        for v in range(4):
            sample = raw['shape'][4*i + v]
            answer = sample['answer'].splitlines()
            names = [s.split()[1] for s in answer]
            clauses = dict(line.split(': ', 1) for line in sample['prompt'].splitlines()[2:4])
            noisy = []
            for j in range(2):
                # Same site, signals and target as an exhaustively checked mutation.
                form = sample['forms'][j]
                rhs, _, bad = tr.rule(form, sample['inputs'][j*4:4*j+4])
                sign = rhs.replace('!', '', 1) if '!' in rhs else '!' + rhs
                change = (bad, sign, rhs.replace('&&', '||', 1))[(i+v+j) % 3]
                noisy.append('assign ' + names[j] + ' = ' + change + ';')
            for mask in range(4):
                draft = '\n'.join(noisy[j] if mask & (1 << j) else answer[j] for j in range(2))
                for key, rows in data.items():
                    reverse = bool((mask.bit_count() % 2) if key == 'linked' else i // 4)
                    rows.append(dict(group=i, mask=mask, starter=pin(draft),
                                     prompt=h.request(draft, names, [clauses[n] for n in names], reverse),
                                     answer=sample['answer']))
    for rows in data.values():
        require(len({r['prompt'] for r in rows}) == 128, 'Duplicate pair')
    return data


def audit(validate=False):
    data = generate()
    results = {}
    raw = tr.generate(metadata=True, balanced=True)[0]['shape']
    for key, rows in data.items():
        counts = Counter()
        for k, row in enumerate(rows):
            x = raw[k//4]
            lines = row['prompt'].splitlines()
            reverse = lines[2].split(':')[0] != lines[0].split()[1]
            counts[tuple(x['forms']), reverse, row['mask']] += 1
            if validate:
                for j, form in enumerate(x['forms']):
                    names = tuple(x['inputs'][j*4:j*4+4])
                    target = [int(tr.oracle(form, *(bool(w & (1 << n)) for n in range(4)))) for w in range(16)]
                    before = tr.truth(names, lines[j].split(' = ')[1][:-1])
                    after = tr.truth(names, row['answer'].splitlines()[j].split(' = ')[1][:-1])
                    require(after == target and (before != target) == bool(row['mask'] & (1 << j)),
                            'Undetected mutation')
        results[key] = dict(rows=len(rows), cells=len(counts),
                            reverse=sum(n for (_, rev, _), n in counts.items() if rev),
                            odd_from_order=sum(n for (_, rev, m), n in counts.items() if rev == (m in (1, 2))))
    require(results['crossed']['cells'] == 128 and results['linked']['cells'] == 64, 'Order confounding')
    return results


def replace_connector(lines):
    # A specification-blind shortcut. Replace only the first binary operator if it is OR.
    return [re.sub(r'&&|\|\|', '&&', line, count=1) for line in lines]


def shortcut():
    data = tr.generate(metadata=True, balanced=True)[0]
    rows = data['connect']
    res = dict(train_exact=sum(replace_connector(r['prompt'].splitlines()[:2]) ==
                               r['answer'].splitlines() for r in rows))
    for key, arm in data.items():
        def predicts(r):
            a, b = r['forms']
            lines = r['prompt'].splitlines()
            reverse = lines[2].split(':')[0] != lines[0].split()[1]
            return (reverse ^ (a >= 4) ^ (b >= 4)) == (r['mask'] in (1, 2))
        res[key] = sum(map(predicts, arm))
    for panel in ('blind', 'camouflage'):
        score = Counter()
        refs = {(r['obj'], r['version']): h.lines(r['good'], r['names']) for r in h.objects(panel)}
        for t in h.tasks(panel):
            if t['mask']:
                changes = replace_connector(h.lines(t['draft'], t['names']))
                score.update(n=1, exact=changes == refs[t['obj'], t['version']])
        res[panel] = score
    return res
