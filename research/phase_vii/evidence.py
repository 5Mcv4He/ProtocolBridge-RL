"""Generate two-stage, counterfactually balanced diagnosis problems from measured pins."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import read, write
from research.phase_vi.sequences import WORDS, identity, Sequence, ports


def candidates(root, index):
    for row in map(json.loads, index.read_text().splitlines()):
        d = root/'allpairs'/row['task']
        job = Sequence(**read(d/'job'))
        gate = read(d/'gate')
        require(job.name == row['task'] and job.parents == row['parents'], 'Parent drift')
        values = []
        for parent, rtl, digest in zip(job.parents, (job.ref, job.second), gate['behaviors'], strict=True):
            sha = pin(rtl)
            trace = read(root/'allclock'/'results'/(sha+'.json'))
            v = trace['values']
            require(sha == trace['sha'] == parent['sha'] and identity(v) == digest and
                    trace['signature'] == identity([ports(rtl), WORDS, v]), 'Trace drift')
            values.append(v)
        # A byte lane of the output bus, zero extended at MSB. Include short and long stimuli.
        pairs = list(zip(*values, strict=True))
        options = []
        for start in range(0, len(pairs[0][0]), 8):
            lane = [(int(a, 2) >> start & 255, int(b, 2) >> start & 255) for a, b in pairs]
            miss = [i for i, (a, b) in enumerate(lane) if a == b]
            if not miss:
                continue
            for i, (a, b) in enumerate(lane):
                if a != b:
                    j = min(miss, key=lambda j: (abs(len(WORDS[i])-len(WORDS[j])), j))
                    options.append(dict(shift=start, hit=WORDS[i], miss=WORDS[j], pair=[a, b], same=lane[j][0]))
        yield dict(task=job.name, family=row['family'], group=row['connected'],
                   parents=[p['sha'] for p in job.parents]), options


def select(entries):
    counts = Counter(row['group'] for row, _ in entries)
    require(len(counts) == 2, 'Revisit holdout definition')
    holdout = min(counts, key=counts.get)
    rng = random.Random(309)
    rng.shuffle(entries)
    entries.sort(key=lambda r: r[0]['group'] != holdout)
    seen = set()
    used = set()
    for row, options in entries:
        rng.shuffle(options)
        if used.intersection(row['parents']):
            continue
        for item in options:
            signature = tuple(sorted(item['pair']))
            if signature in seen:
                continue
            seen.add(signature)
            used.update(row['parents'])
            split = 'external' if row['group'] == holdout else 'development' if rng.random() < .18 else 'fit'
            yield dict(**row, **item, split=split)
            break


def cases(row, mode):
    """Intervene on observation and on the binding of letters to traces."""
    for swap in (0, 1):
        a, b = row['pair'][::1-2*swap]
        c = row['same']
        hit = ''.join(map(str, row['hit']))
        miss = ''.join(map(str, row['miss']))
        for truth, obs in enumerate((a, b)):
            def render(x):
                return format(x, '08b') if mode == 'bits' else str(x).zfill(3)
            left, right, value = map(render, (a, b, obs))
            if mode == 'blind':
                value = '?'
            data = f'A={left} B={right}'
            if mode == 'reverse':
                data = f'B={right} A={left}'
            if mode == 'select':
                tests = [f'A: {left} vs {right}', f'B: {c:03} vs {c:03}']
                if truth:
                    tests = [f'A: {c:03} vs {c:03}', f'B: {left} vs {right}']
                question = 'Which test separates the two RTLs? ' + ' | '.join(tests)
            elif mode == 'chain':
                lines = [f'{hit}: {data}', f'{miss}: A={c:03} B={c:03}']
                if swap:
                    lines.reverse()
                question = ('Two revisions predict these test bytes. ' + ' | '.join(lines) +
                            f'. The separating test measured {value}. Which revision is installed?')
            else:
                question = f'Test {hit}. Predicted RTL output byte: {data}. Measured: {value}. Which revision matches?'
            yield dict(task=row['task'], mode=mode, swap=swap, truth=truth, text=question+' Answer A or B.')


if __name__ == '__main__':
    root, index, out = map(Path, sys.argv[1:])
    entries = list(candidates(root, index))
    panel = list(select(entries))
    print(len(entries), sum(bool(x) for _, x in entries), Counter(x['split'] for x in panel))
    write(out, panel)
