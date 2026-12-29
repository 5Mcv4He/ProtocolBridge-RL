"""Produce polarity vs missing/extra logic contrasts with matched correct targets."""
from random import Random
from functools import lru_cache
from . import handoff as h, pins, whole
from research.phase_vi.assets import require, pin


def rule(form, signals):
    a, b, c, d = signals
    return [
        (f'{a} && !{b}', f'{a} high when {b} is clear', f'{a} && !{c}'),
        (f'{a} && (!{b} || {c})', f'{a} high and either {b} clear or {c} high', f'{a} && !{b}'),
        (f'{a} && {b} && !{c}', f'{a} and {b} both high with {c} clear', f'{a} && {b}'),
        (f'{a} && !{b} && (!{c} || {d})',
         f'{a} high and {b} low, requiring {c} low unless {d} is set', f'{a} && (!{c} || {d})'),
        (f'{a} && {b}', f'{a} and {b} both set', f'{a} && {b} && !{d}'),
        (f'!{a} && ({b} || {c})', f'{a} low with at least one of {b} and {c} high', f'!{a} && {b}'),
        (f'{a} && !{b} && !{c}', f'{a} high while both {b} and {c} are clear', f'{a} && !{b} && {d}'),
        (f'{a} && {b} && (!{c} || !{d})',
         f'{a} and {b} high, except if {c} and {d} are both high', f'{a} && !{c} && !{d}'),
    ][form]


def oracle(form, a, b, c, d):
    """Reject independent blockers before considering overrides."""
    if form in (0, 1, 3, 6) and b:
        return bool(a and form == 1 and c)
    if form == 5:
        return not a and (b or c)
    if not a:
        return False
    if form in (2, 4, 7) and not b:
        return False
    return {0: True, 1: True, 2: not c, 3: d or not c,
            4: True, 6: not c, 7: not (c and d)}[form]


@lru_cache(None)
def truth(names, rhs):
    ports = ''.join(f'wire {name} = d[{i}];\n' for i, name in enumerate(names))
    src = whole.HEADER + '\n' + ports + 'assign y = ' + rhs + ';\nendmodule'
    seq = [(0, w) for w in range(16)]
    observed, _ = pins.simulate(src, seq)
    return observed


def generate(validate=False, metadata=False, balanced=False):
    rng = Random(551405)
    vocab = 'request_in valid_q fence locked active_q wake cancel_q ready_q holdoff inhibit issue_q throttle ack_q retry_q flag priority_q grant_q stall_q empty_q full_q retire_q kick block_q alloc_q'.split()
    results = 'read_now move forward sample shift keep launch_q clear_q pulse finish'.split()
    data = {'sign': [], 'shape': []}
    if balanced:
        data['connect'] = []
    evidence = []
    for i in range(16):
        names = rng.sample(results, 2)
        inputs = rng.sample(vocab, 8)
        # Each four-example group changes rules independently on both outputs.
        table = [(i % 4, i % 4 + 4), ((i + 2) % 4, (i + 2) % 4 + 4)]
        for variant in range(4):
            mask = variant ^ (i // 4 if balanced else (i // 2) % 4)
            reverse = bool(((i // 4) ^ (i // 8)) & 1) if balanced else bool(i & 2)
            clauses, answers = [], []
            drafts = {k: [] for k in data}
            for j, name in enumerate(names):
                signals = tuple(inputs[j * 4:j * 4 + 4])
                form = table[j][(variant >> j) & 1]
                rhs, desc, bad = rule(form, signals)
                answer = f'assign {name} = {rhs};'
                clauses.append(f'Assert {name} exactly for {desc}.')
                answers.append(answer)
                wrong = {'sign': rhs.replace('!', '', 1) if rhs.startswith('!') else '!' + rhs,
                         'shape': bad}
                if i % 2 and '!' in rhs and not rhs.startswith('!'):
                    wrong['sign'] = rhs.replace('!', '', 1)
                if balanced:
                    wrong['connect'] = rhs.replace('&&', '||', 1)
                for arm, lines in drafts.items():
                    lines.append(f'assign {name} = {wrong[arm]};' if mask & (1 << j) else answer)
                if validate:
                    spec = [int(oracle(form, *(bool(x & (1 << b)) for b in range(4)))) for x in range(16)]
                    require(spec == truth(signals, rhs), 'Incorrect label')
                    traces = {k: truth(signals, expr) for k, expr in wrong.items()}
                    require(all(s != spec for s in traces.values()), 'Equivalent mutant')
                    evidence.append(dict(group=i, variant=variant, gate=name, rule=form, mask=mask,
                                         valid=pin(str(spec)), faulty={k: pin(str(t)) for k, t in traces.items()}))
            for arm, lines in drafts.items():
                draft = '\n'.join(lines)
                data[arm].append(dict(group=i, mask=mask, starter=pin(draft),
                                     prompt=h.request(draft, names, clauses, reverse), answer='\n'.join(answers)))
                if metadata:
                    data[arm][-1].update(inputs=inputs, forms=[table[j][variant >> j & 1] for j in range(2)])
    for rows in data.values():
        require(len({r['prompt'] for r in rows}) == 64, 'Repeated prompt')
    require([r['answer'] for r in data['sign']] == [r['answer'] for r in data['shape']], 'Label change')
    return data, evidence
