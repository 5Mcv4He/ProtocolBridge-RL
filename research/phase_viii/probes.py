"""Test policies for two-gate repair using only public black-box responses."""
from collections import Counter
from functools import lru_cache

from random import Random
import os

from research.phase_vi.assets import require, pin
from research.phase_vii.generalization import handoff as h, handoff_tool, whole, pins
from . import tasks


@lru_cache(None)
def sequences(length=9):
    require(length in (9,33), 'Unregistered cost')
    if length == 33:
        extra = Random(40819)
        return tuple(seq+tuple((0, extra.randrange(65536)) for _ in range(24)) for seq in BANK)
    rng = Random(40818)
    return tuple(tuple([(1, 0)] + [(0, rng.randrange(65536)) for _ in range(length-1)]) for _ in range(8))


BANK = sequences()
PATTERNS = ('aa','bb','dd','ab','ba','ad','da','bd','db')


@lru_cache(2048)
def simulate(text, prefix, length=9):
    if not whole.permitted(text):
        return None
    seq = [edge for burst in sequences(length) for edge in burst]
    try:
        results, _ = pins.simulate(whole.ports.strip_comments(text), seq)
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile:', 'Incomplete or unknown measurement')):
            raise
        sentinel = whole.HEADER+'\nassign y = d;\nendmodule'
        require(pins.simulate(sentinel, seq)[0] == [d for _,d in seq], 'Simulator unavailable')
        return None
    return tuple(tuple(results[i:i+length]) for i in range(0,len(seq),length))


def combine(draft, names, a, b, strategy):
    """No contract version, target gate, damage or reference available to the generator."""
    if strategy == 'heuristic':
        a, b = [h.merge(draft, names, [tasks.change(s, key) for s in h.lines(draft, names)])
                for key in ('logic','swap')]
    else:
        require(strategy == 'model', 'Unknown proposer')
    bank = {k: h.lines(text, names) for k,text in [('d', draft), ('a', a), ('b', b)] if text}
    out = {}
    for label in PATTERNS:
        if all(k in bank for k in label):
            variant = h.merge(draft, names, [bank[k][j] for j,k in enumerate(label)])
            if variant not in out.values():
                out[label] = variant
    return out


def select(predictions, observe, active):
    remaining = list(predictions)
    queries = []
    for i in range(2):
        if not remaining:
            break
        def diversity(index):
            blocks = Counter(predictions[k][index] for k in remaining)
            return -sum(n*n for n in blocks.values())
        q = max((i for i in range(len(BANK)) if i not in queries), key=diversity) if active else i
        observed = observe(q)
        queries.append(q)
        remaining = [k for k in remaining if predictions[k][q] == observed]
    return (remaining[0] if remaining else None), queries, len(remaining)


def alternatives(study, run, strategy):
    from .study import STUDIES
    info = STUDIES[study]
    rows = run['result']['rows']
    cases = tasks.cases(info.panel)
    require(len(cases) == len(rows), 'Misaligned responses')
    for i in range(0,len(cases),2):
        t, u = cases[i:i+2]
        require(t['draft'] == u['draft'] and [x['id'] for x in rows[i:i+2]] == [t['id'], u['id']],
                'Unpaired model outputs')
        args = [t['draft'], t['names']]
        proposals = [handoff_tool.patch(*args, x['text'], info.mode) for x in rows[i:i+2]]
        bank = combine(*args, *proposals, strategy)
        yield t, bank


def propose(study, run, strategy, length=9):
    from .study import STUDIES
    info = STUDIES[study]
    api = tasks.source(info.panel)
    for t, bank in alternatives(study, run, strategy):
        observations = {}
        def observe(index):
            if index not in observations:
                observations[index] = tuple(api._MODELS[t['obj']](t['version'], sequences(length)[index]))
            return observations[index]
        hypotheses = {k: v for k,text in bank.items()
                      if (v := simulate(text, os.environ.get('IV'), length)) is not None}
        require(bool(hypotheses), 'Even starter failed screening')
        for active in (False, True):
            choice, queries, survivors = select(hypotheses, observe, active)
            text = bank[choice] if choice else None
            yield t, bank, text, dict(run=run['run'] if strategy == 'model' else 'no-model',
                panel=info.panel, strategy=strategy, length=length, id=t['id'].rsplit('/',1)[0], active=active,
                candidates={k:pin(s) for k,s in bank.items()}, simulated=len(hypotheses),
                choice=choice, queries=queries, survivors=survivors)


def audit(study, run, strategy, length=9):
    """Verify after selection. An empty public survivor set leads to abstention."""
    from .verify import mismatches
    plans = list(propose(study, run, strategy, length))
    for t, bank, text, record in plans:
        good = [k for k,s in bank.items() if mismatches(record['panel'], t, s) == set()]
        yield dict(record, available=good, passed=record['choice'] in good)


def summarize(rows):
    tables = {}
    for row in rows:
        key = row['run'].split('-')[0]+'-'+row['run'].split('-')[-1] if row['strategy']=='model' else row['panel']+'-heuristic'
        key += '-'+str(row['length'])
        method = 'active' if row['active'] else 'fixed'
        stats = tables.setdefault(key, {}).setdefault(method, Counter())
        damaged = not row['id'].endswith('/0')
        selected = row['choice'] is not None
        stats.update(pairs=1, proposals=len(row['candidates']), measured=row['simulated'],
                     queries=len(row['queries']), passed=row['passed'], chosen=selected,
                     missed=bool(row['available']) and not row['passed'],
                     no_solution=not row['available'], false_accept=selected and not row['passed'],
                     damaged=damaged, fixed=damaged and row['passed'],
                     preserved=not damaged and row['passed'], abstain=not selected)
    return tables
