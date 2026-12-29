"""Independent truth tables for the priority editor. No dynamic execution of HDL as Python."""
from collections import Counter

import re
from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import pins, whole
from . import tasks

IDENT = r'\b[A-Za-z_]\w*'
TERM = r'!?[A-Za-z_]\w*'


def plain(text):
    return text.replace('not ', '!').replace(' and ', ' && ').replace(' or ', ' || ')


def rule(line):
    name, clause = line.split(': ', 1)
    m = re.fullmatch(r'when (\w+) is high, use (.+)\. Otherwise use (.+)\.', clause)
    if not m:
        m = re.fullmatch(r'(\w+)=1 -> (.+) \| \1=0 -> (.+)\.', clause)
    require(bool(m), 'Unsupported rule grammar')
    return name, tuple(plain(x) for x in m.groups())


def component(expr, values):
    x = expr.strip()
    while x.startswith('(') and x.endswith(')'):
        x = x[1:-1].strip()
    def bit(v):
        return values[v.lstrip('!')] != v.startswith('!')
    if re.fullmatch(TERM, x):
        return bit(x)
    m = re.fullmatch(f'({TERM})\\s*(&&|\\|\\|)\\s*({TERM})', x)
    require(bool(m), 'Unexpected clause '+x)
    a, op, b = m.groups()
    return (bit(a) and bit(b)) if op == '&&' else (bit(a) or bit(b))


def expected(names, parts):
    rows = []
    for bits in range(16):
        values = {x: bool(bits >> j & 1) for j,x in enumerate(names)}
        rows.append(int(component(parts[1] if component(parts[0], values) else parts[2], values)))
    return rows


def measure(expressions):
    """Pack independent single-bit functions onto separate pins to amortize compilation."""
    for start in range(0, len(expressions), 16):
        group = expressions[start:start+16]
        rtl = [whole.HEADER]
        for bit, (names, expr) in enumerate(group):
            mapped = re.sub(IDENT, lambda m: 'd['+str(names.index(m[0]))+']', expr)
            rtl.append(f'assign y[{bit}] = {mapped};')
        rtl += [f"assign y[{bit}] = 1'b0;" for bit in range(len(group), 16)]
        rtl.append('endmodule')
        data = pins.simulate('\n'.join(rtl), [(0,x) for x in range(16)])[0]
        for j in range(len(group)):
            yield [(w >> j) & 1 for w in data]


def expressions(text):
    return dict(re.findall(r'assign\s+(\w+)\s*=\s*([^;]+);', text))


def validate(data):
    rows, exprs = [], []
    for arm, train in data.items():
        seen = set()
        for i, sample in enumerate(train):
            lines = sample['prompt'].splitlines()
            specs = dict(rule(x) for x in lines[-3:-1])
            labels = expressions(sample['answer'])
            draft = expressions(sample['prompt'])
            require(sample['prompt'] not in seen and len(specs) == 2 and specs.keys() <= labels.keys(),
                    'Malformed training example')
            seen.add(sample['prompt'])
            for j, (name, parts) in enumerate((n, specs[n]) for n in labels if n in specs):
                names = sorted(set(re.findall(IDENT, ' '.join(parts))))
                require(len(names) == 4, 'Expected four inputs')
                exprs.extend([(names,labels[name]),(names,draft[name])])
                rows.append((arm, i, name, expected(names, parts), bool(sample['mask'] >> j & 1)))
    results = iter(measure(exprs))
    evidence = []
    for arm, i, name, truth, damaged in rows:
        good, bad = next(results), next(results)
        require(truth == good and (good != bad) == damaged, 'Wrong label or damage')
        evidence.append(dict(arm=arm, example=i, signal=name, table=pin(str(truth)),
                             draft=pin(str(bad)), errors=sum(a!=b for a,b in zip(good,bad))))
    return evidence


def inventory(data):
    output = {}
    for name, rows in data.items():
        output[name] = dict(rows=len(rows), unique_prompts=len({r['prompt'] for r in rows}),
                            unique_drafts=len({r['starter'] for r in rows}),
                            labels=len({r['answer'] for r in rows}),
                            masks=Counter(str(r['mask']) for r in rows))
    return output
