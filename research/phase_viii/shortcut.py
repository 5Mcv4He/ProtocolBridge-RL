"""Specification-blind baselines on two named gates under every free input row.

One trial per contract and fault mask. Description order and repeat runs do not
increase the denominator. Each gate has four inputs (16 rows). If draft and
target use different inputs we compare over their union. These are local truth
tables, not sequential pin scores. Lookup ceilings can memorize literal names
absent from a draft. None of the fixed transformations introduce names.
"same_order" compares first occurrences only. changed_rows defaults to a
denominator of 16 per gate unless expanded_rows gives a different support.
"""
from collections import Counter, defaultdict
from functools import lru_cache
import json
import re

from research.phase_vi.assets import require
from research.phase_vii.generalization.handoff import lines
from .tasks import cases


# Each operator is applied uniformly to both sites. No target text, signal roles,
# mask, indication of the damaged site, object name or version enters this step.
def guesses(rhs):
    yield 'copy', rhs
    yield 'swap_arms', tuple((s, b, a) for s, a, b in rhs)
    for label, old, new in (
            ('and_to_or', '&&', '||'), ('or_to_and', '||', '&&'),
            ('or_to_and_not', '|| ', '&& !'), ('and_to_or_not', '&& ', '|| !'),
            ('strip_negation', '!', '')):
        yield label, tuple((s, a.replace(old, new), b.replace(old, new)) for s, a, b in rhs)
    # Flip one occurrence, even when both arms use the same signal.
    positions = min(len(re.findall(r'\w+', a + ' ' + b)) for _, a, b in rhs)
    for index in range(positions):
        out = []
        for s, a, b in rhs:
            body = a + ' : ' + b
            offset = list(re.finditer(r'\w+', body))[index].start()
            yes, no = (body[:offset] + '!' + body[offset:]).split(' : ')
            out.append((s, yes, no))
        yield 'flip_operand_' + str(index+1), tuple(out)


def _terms(text, names):
    def parse(line):
        _, rhs = line.rstrip(';').split(' = ')
        # Only the two existing renderers are admitted. Optional parentheses
        # wrap entire branches, never subexpressions within a branch.
        match = re.fullmatch(r'(\w+) \? (.+) : (.+)', rhs)
        require(match is not None, 'Expected a conditional assignment')
        select, high, low = match.groups()
        def clean(branch):
            if branch.startswith('(') and branch.endswith(')'):
                branch = branch[1:-1]
            require(re.fullmatch(r'!?\w+(?: (?:&&|\|\|) !?\w+)?', branch), 'Unexpected branch')
            return branch
        return select, clean(high), clean(low)
    return tuple(parse(line) for line in lines(text, names))


def _signals(expression):
    select, high, low = expression
    for arm in (high, low):
        operands = re.findall(r'\w+', arm)
        require(select not in operands and len(set(operands)) == len(operands),
                'Invalid use of selector or duplicate operand in one arm')
    # Names are indexed by first appearance. A shared input occupies one column.
    names = tuple(dict.fromkeys(re.findall(r'\w+', ' '.join(expression))))
    require(len(names) == 4, 'Expected four different scalar inputs')
    return names


@lru_cache(None)
def _columns(width):
    require(4 <= width <= 8, 'Expected the union of two four-input gates')
    return tuple(sum(((row >> bit) & 1) << row for row in range(1 << width))
                 for bit in reversed(range(width)))


@lru_cache(None)
def _table(expression, names):
    """Index from the all-zero row, with names[0] as the most significant input."""
    select, high, low = expression
    values = dict(zip(names, _columns(len(names)), strict=True))
    mask = (1 << (1 << len(names))) - 1
    def branch(text):
        words = text.split()
        def literal(token):
            name = token.lstrip('!')
            return values[name] ^ (mask if (len(token)-len(name)) % 2 else 0)
        if len(words) == 1:
            return literal(text)
        a, b = literal(words[0]), literal(words[2])
        require(len(words) == 3 and words[1] in ('&&', '||'), 'Unknown connective')
        return a & b if words[1] == '&&' else a | b
    sel = values[select]
    return (sel & branch(high)) | (~sel & branch(low))


def _oracle(keys, labels):
    # Most frequent answer *on these same references*. Optimistic table-lookup
    # ceiling for one deterministic output per feature. Not a deployable model.
    buckets = defaultdict(Counter)
    for key, answer in zip(keys, labels, strict=True):
        buckets[key][answer] += 1
    return dict(keys=len(buckets), correct=sum(max(b.values()) for b in buckets.values()))


def audit(panel):
    samples = [x for x in cases(panel) if not x['reverse']]
    scores = defaultdict(Counter)
    inputs = defaultdict(list)
    shared = defaultdict(dict)
    overlap = Counter()
    for t in samples:
        draft = _terms(t['draft'], t['names'])
        expected = _terms(t['good'], t['names'])
        order = tuple(map(_signals, draft))
        mask = t['mask']
        category = ('clean', 'single', 'single', 'double')[mask]
        goal = tuple(map(_signals, expected))
        extra = tuple(tuple(sorted(set(g) - set(d))) for g, d in zip(goal, order, strict=True))
        scope = tuple(d + x for d, x in zip(order, extra, strict=True))

        def tables(pair, columns=scope):
            return tuple(_table(e, names) for e, names in zip(pair, columns, strict=True))
        target = tables(expected)
        before = tables(draft)
        for i, names in enumerate(order):
            require(bool(mask & (1 << i)) == (before[i] != target[i]), 'Unobservable gate fault')
            if mask == 3:
                overlap.update(gates=1, same_signals=set(names) == set(goal[i]), same_order=names == goal[i])
        # Keys contain only draft information. Lexical labels include the exact
        # support since each of the four operands is essential in this grammar.
        # Anonymous labels use draft positions plus any extra literal names.
        names = tuple(tuple(sorted(n)) for n in order)
        support = tuple(tuple(sorted(g)) for g in goal)
        lexical = (support, tables(expected, support))
        shape = tables(draft, order)
        for group in (category, 'all'):
            inputs[group].append((t['draft'], names, shape, (extra, target), lexical))
        if mask == 3:
            shared[t['obj']][t['version']] = (t['draft'], expected)
        for strategy, pair in guesses(draft):
            prediction = tables(pair)
            matches = [p == q for p, q in zip(prediction, target, strict=True)]
            fixed = sum(hit for j, hit in enumerate(matches) if mask & (1 << j))
            scores[strategy].update(gates=sum(matches), repaired_gates=fixed, correct=all(matches),
                                    **{category: all(matches)})
    paired, expanded = {}, {}
    for obj, versions in shared.items():
        (a, first), (b, second) = versions[0], versions[1]
        differing, rows = [], []
        for x, y in zip(first, second, strict=True):
            columns = tuple(sorted(set(_signals(x)) | set(_signals(y))))
            differing.append((_table(x, columns) ^ _table(y, columns)).bit_count())
            rows.append(1 << len(columns))
        if any(n != 16 for n in rows):
            expanded[obj] = rows
        require(a == b and all(differing), 'Missing conflicting targets for same starter')
        paired[obj] = differing
    bounds = {}
    for group, examples in inputs.items():
        drafts, names, shapes, targets, lexical = zip(*examples)
        bounds[group] = dict(trials=len(examples), full_draft=_oracle(drafts, lexical),
                             signals=_oracle(names, lexical), shape=_oracle(shapes, targets))
    return dict(trials=len(samples), gates=2*len(samples),
                damaged_gates=sum(t['mask'].bit_count() for t in samples),
                fixed=dict(scores), ceilings=bounds,
                shared=dict(pairs=len(paired), both_correct_ceiling=0, changed_rows=paired,
                            same_vocabulary=overlap, **({'expanded_rows': expanded} if expanded else {})))


def report():
    return {panel: audit(panel) for panel in ('dev', 'reserve', 'exotic')}


if __name__ == '__main__':
    print(json.dumps(report(), sort_keys=True, indent=2))
