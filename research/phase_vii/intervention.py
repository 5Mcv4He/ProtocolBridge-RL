"""Counterfactuals on pairs of real revisions. A distinguishing test need not identify a bug."""
import json
import random
import re
from dataclasses import dataclass, asdict
from pathlib import Path

from research.phase_vi.sequences import Sequence, WORDS, fresh, identity, pin, ports, alphabet
from research.phase_vi.pipeline import read, write
from research.phase_vi.assets import require

ARMS = ('base', 'prefix', 'legend', 'witness')


def decode(sig, symbol):
    value = alphabet(sig)[symbol]
    fields = {}
    for key, width in reversed(sig[0]):
        fields[key] = value % (1 << width)
        value >>= width
    return dict(reversed(list(fields.items())))


@dataclass
class Probe(Sequence):
    hint: tuple = ()

    @property
    def name(self):
        return 'probe_' + identity(['decompose-1', super().name, self.hint])[:20]

    def spec(self):
        require(self.kind in ARMS, 'Unexpected intervention')
        text = super().spec()
        if self.kind == 'base':
            return text
        text = ('One minimum word begins with ' + json.dumps(self.hint)
                + ' and has one more symbol. Any shortest distinction counts.\n' + text)
        if self.kind == 'legend':
            return ('Decoded input pins by symbol index, in order from 0 to 3:\n' +
                    json.dumps([decode(ports(self.ref), i) for i in range(4)]) + '\n' + text)
        if self.kind == 'witness':
            return (text[:text.index('return only')] +
                    'return only the word, a JSON array of symbol indices (0 to 3).\n' +
                    text[text.index('Pack inputs'):])
        return text

    def _grade(self, src, measure):
        if self.kind != 'witness':
            return super()._grade(src, measure)
        if len(src) > 256 or not re.fullmatch(r'[0-9,\[\]\s]+', src):
            return None, 'invalid_submission', {}
        try:
            word = json.loads(src)
        except ValueError:
            return None, 'invalid_submission', {}
        if not isinstance(word, list) or tuple(word) not in WORDS:
            return None, 'invalid_submission', {}
        x, y = measure()
        i = WORDS.index(tuple(word))
        result, category, details = super()._grade(
            json.dumps([word, int(x[i], 2), int(y[i], 2)]), lambda: (x, y))
        del details['predict']
        return result, category, details


def panel(root, out, index, size=16):
    rng = random.Random(73261)
    rows = [json.loads(line) for line in index.read_text().splitlines()]
    eligible = {}
    for row in rows:
        if row['length'] == 3:
            eligible.setdefault(row['family'], []).append(row['task'])
    selected = rng.sample(sorted(eligible), size)
    batches = []
    for family in selected:
        name = rng.choice(sorted(eligible[family]))
        pair = Sequence(**read(root/name/'job'))
        old = read(root/name/'gate')
        require(pair.name == old['name'] == name and old['parents'] == pair.parents and
                old['spec'] == pin(pair.spec()), 'Changed parent')
        x, y = fresh(pair.ref), fresh(pair.second)
        require([identity(x), identity(y)] == old['behaviors'], 'Changed measurement')
        i = next(i for i in range(len(x)) if x[i] != y[i])
        require(len(WORDS[i]) == 3, 'Not depth three')
        jobs = []
        for kind in ARMS:
            p = Probe(pair.ref, pair.second, pair.parents, kind=kind,
                      hint=WORDS[i][:-1] if kind != 'base' else ())
            good, bad = ((WORDS[i], [0]) if kind == 'witness' else
                         ([WORDS[i], int(x[i], 2), int(y[i], 2)], [[0], 0, 0]))
            checks = [p.grade(json.dumps(v)) for v in (bad, good)]
            require([v[0] for v in checks] == [0, 1], 'Invalid controls')
            d = out/p.name
            write(d/'job', asdict(p))
            write(d/'gate', dict(name=p.name, spec=pin(p.spec()), start=pin(p.initial()),
                                  parents=p.parents, results=checks, base=name,
                                  family=family, connected=next(r['connected'] for r in rows
                                                                if r['task'] == name)))
            jobs.append(p.name)
        rng.shuffle(jobs)
        batches.extend(jobs)
    write(out/'order.json', batches)


if __name__ == '__main__':
    import sys
    panel(*map(Path, sys.argv[1:]))
