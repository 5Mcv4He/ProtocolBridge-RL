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
        errors = {k:mismatches(record['panel'], t, s) for k,s in bank.items()}
        good = [k for k,e in errors.items() if e == set()]
        unknown = [k for k,e in errors.items() if e is None]
        yield dict(record, available=good, unmeasured=unknown, passed=record['choice'] in good)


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
                     oracle_edges=row['length']*len(row['queries']),
                     screened_edges=row['length']*len(BANK)*row['simulated'],
                     unmeasured=len(row['unmeasured']),
                     no_confirmed_solution=not row['available'],
                     unresolved_bank=not row['available'] and bool(row['unmeasured']),
                     unknown_choice=row['choice'] in row['unmeasured'],
                     false_accept=selected and not row['passed'] and row['choice'] not in row['unmeasured'],
                     damaged=damaged, fixed=damaged and row['passed'],
                     preserved=not damaged and row['passed'], abstain=not selected)
    return tables


def reconcile(rows, runs):
    from .study import STUDIES
    expected = set()
    for name in runs:
        info = STUDIES[name.split('-')[0]]
        if info.panel == 'dev' or info.layout != 'plain':
            continue
        for t in tasks.cases(info.panel)[::2]:
            for length in (9,33):
                for role in (name,'no-model'):
                    expected.add((role,info.panel,t['id'].rsplit('/',1)[0],length))
    seen = {}
    for r in rows:
        key=(r['run'],r['panel'],r['id'],r['length'])
        require(key in expected and 0 < len(r['queries']) <= 2 and
                len(set(r['queries']))==len(r['queries']) and
                all(0<=i<len(BANK) for i in r['queries']), 'Missing study or query drift')
        require(r['passed']==(r['choice'] in r['available']) and
                (r['choice'] is None or r['choice'] in r['candidates']), 'Selection drift')
        pair=seen.setdefault(key,{})
        require(r['active'] not in pair, 'Repeated selection')
        pair[r['active']]=(r['candidates'],r['available'],r['unmeasured'])
    require(set(seen)==expected and all(len(p)==2 and p[True]==p[False] for p in seen.values()),
            'Unmatched active and fixed probes')


def paired(rows):
    """Policies share model calls. Counts are opportunities, not independent draws."""
    index = {(r['run'],r['id'],r['active'],r['length']):r for r in rows if r['strategy']=='model'}
    out = {}
    for tag,mode,length in [('adaptive9', True,9),('adaptive33', True,33),('extend',False,33)]:
        d=Counter()
        files=set()
        errors=Counter()
        for (run,ident,active,size),b in index.items():
            if active!=mode or size!=length:
                continue
            a=index[run,ident,False,length if active else 9]
            require(a['candidates']==b['candidates'], 'Unmatched candidate banks')
            def wrong(x):
                return x['choice'] is not None and x['choice'] not in x['unmeasured'] and not x['passed']
            d.update(n=1, changed=a['choice']!=b['choice'], before=a['passed'], after=b['passed'],
                     changed_indices=a['queries']!=b['queries'], won=not a['passed'] and b['passed'],
                     lost=a['passed'] and not b['passed'], false_before=wrong(a), false_after=wrong(b),
                     unresolved=int(bool(b['unmeasured'])), no_pass=not b['available'],
                     before_oracle=len(a['queries'])*a['length'],after_oracle=len(b['queries'])*length,
                     after_screened=b['simulated']*len(BANK)*length,
                     before_screened=a['simulated']*len(BANK)*a['length'])
            if wrong(a):
                errors[ident.split('/')[0]]+=1
                files.add(a['candidates'][a['choice']])
        out[tag]=dict(d, distinct_errors_before=len(files), errors_before=errors)
    return out
