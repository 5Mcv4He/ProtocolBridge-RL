"""History-based independent check of the two-field systems. VCS sees no labels."""
from collections import Counter
from random import Random
from . import two_fields as tf
from .double_review import frozen
from research.phase_vi.assets import require, pin
from ..archive import save
from .holdout import REPORT


def initial_events():
    rng = Random(728118)
    for channel in range(64):
        yield 1, 0
        for i in range(68):
            yield 0, 0xa000 | channel
        yield 0, 0xc000
        yield 0, 0x8000
    for _ in range(44):
        yield 1, 0
        for _ in range(59):
            yield 0, rng.randint(0, 65535)


def events():
    yield from initial_events()
    # Long runs and random data missed a narrow duration defect. Explicitly
    # interrupt each of 14 possible short lengths with a non-sampling cycle.
    for length in range(14):
        yield 1, 0
        for i in range(length):
            yield 0, 0x8018
            yield 0, 0
        yield 0, 0x8001


def expected(obj, v, stream):
    """Count sampled runs since the previous gap, or compare absolute request times."""
    require(obj in ('pulse', 'retry') and v in (0, 1), 'Unknown contract')
    for now, (reset, word) in enumerate(stream):
        valid, ack, again = (bool(word & (1 << b)) for b in (15, 14, 13))
        index = word & 63
        if reset:
            accepted, start, last_gap, samples = [], None, 0, 0
        elif obj == 'pulse':
            if valid:
                if not 23 <= index <= (28, 33)[v]:
                    if 2 <= samples - last_gap <= (5, 9)[v]:
                        accepted.append(now)
                    last_gap = samples + 1
                samples += 1
        elif start is not None:
            if ack or now == start + 64:
                start = None
            elif again and start + 2 <= now <= start + (6, 9)[v]:
                accepted.append(now)
        elif valid and 8 <= index <= (14, 18)[v]:
            start = now
        if obj == 'pulse':
            yield ((len(accepted) & 1023) << 6) | min(samples - last_gap, 63)
        else:
            age = 0 if start is None else now - start
            yield ((len(accepted) & 255) << 8) | (128 if start is not None else 0) | (
                64 if accepted and accepted[-1] == now else 0) | age


def evaluate(get):
    seq = list(events())
    cache = {}
    def trace(text):
        if text not in cache:
            try:
                cache[text] = tf.pins.simulate(tf.whole.ports.strip_comments(text), seq)[0]
            except ValueError as exc:
                if not str(exc).startswith(('Trusted core failed to compile', 'Incomplete or unknown')):
                    raise
                cache[text] = None
        return cache[text]
    truth = {}
    for obj in tf.SYSTEMS:
        for v in (0, 1):
            ref = truth[obj, str(v)] = list(expected(obj, v, seq))
            require(ref == trace(tf.source(obj, v)), 'History model disagrees')
            variants = [tf.source(obj, v, damage=i) for i in range(1, 4)]
            variants.extend(tf.source(obj, v, delta=d) for d in [(1, 0), (-1, 0), (0, 1), (0, -1)])
            for i, text in enumerate(variants):
                bad = trace(text)
                require(bad is not None and bad != ref, f'Weak control {obj}/{v}/{i}')
    for label in ('different', 'revised'):
        for run in get(label + '.ndjson.gz'):
            for y, g in zip(run['result']['rows'], run['grade']['rows'], strict=True):
                text = y['text'].strip()
                require(g['id'] == y['id'] and pin(text) == g['source'], 'Broken link')
                obj, v, mode = y['id'].split('/')
                row = dict(run=run['run'], id=y['id'], object=obj, response=g['source'],
                           primary=g['category'])
                if tf.whole.permitted(text):
                    obs = trace(text)
                    if obs is not None:
                        row.update(trace=pin(str(obs)), open=pin(str([f'{n:016b}' for n in obs])),
                                   errors=sum(a != b for a, b in zip(obs, truth[obj, v], strict=True)))
                yield row


def sample(get, records):
    seq = list(events())
    tb = tf.pins.BENCH.replace('N', str(len(seq))).replace('module tb;', 'module monitor;')
    tb = tb.replace('"vec.hex"', '"input.mem"').replace('Y %b', 'READ %b')
    mem = ''.join(f'{r*65536+d:05x}\n' for r, d in seq)
    texts = {(r['run'], y['id']): y['text'].strip() for label in ('different', 'revised')
             for r in get(label + '.ndjson.gz') for y in r['result']['rows']}
    require(len(texts) == len(records) == 128, 'Incomplete archive')
    seen, selected = set(), set()
    for doc in sorted(records, key=lambda d: (d['response'], d['run'], d['id'])):
        key = (doc['run'], doc['id'])
        text = texts.pop(key)
        require(pin(text) == doc['response'], 'Mismatched answer')
        if 'errors' not in doc:
            continue
        label = 'failure' if doc['errors'] else 'success'
        group = (doc['object'], doc['run'].split('-')[0], label)
        if group in selected or doc['response'] in seen:
            continue
        seen.add(doc['response'])
        selected.add(group)
        src = tf.whole.ports.strip_comments(text)
        yield dict(doc, label=label, source=pin(src), vectors=pin(mem), bench=pin(tb),
                   edges=len(seq)), src, tb, mem


def wave():
    yield from sample(frozen, frozen('history-audit.ndjson.gz'))


def audit(get, validate, industrial):
    rows = get('history-audit.ndjson.gz')
    if validate:
        require(rows == list(evaluate(get)), 'Event check changed')
    result = {}
    for r in rows:
        group = r['run'].split('-')[0]
        ok = r['primary'] == 'pass'
        result.setdefault(group, Counter()).update(
            n=1, primary=ok, resolved='errors' in r, retained=ok and r.get('errors') == 0,
            stress_only=not ok and r.get('errors') == 0)
    if industrial:
        vcs = get('history-vcs.ndjson.gz')
        for (item, *_), rec in zip(sample(get, rows), vcs, strict=True):
            require(all(rec[k] == v for k, v in item.items()), 'VCS sample changed')
        result.update(jobs=len(vcs), roles=Counter(r['label'] for r in vcs),
                      agree=sum(r['industrial'] == r['open'] for r in vcs))
    return result


if __name__ == '__main__':
    save(REPORT / 'history-audit.ndjson.gz', list(evaluate(frozen)))
