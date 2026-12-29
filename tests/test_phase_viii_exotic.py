"""Check the extrapolation boundary and both event machines without simulator use."""
from itertools import product
import re
import unittest

from research.phase_vii.generalization import whole
from research.phase_viii import boundary, exotic, oracle, tasks


def _registers(obj, seq, pair, coverage):
    def gate(which, flags):
        select, high, low = pair[which]
        coverage[which].add(tuple(flags[k] for k in sorted(flags)))
        return oracle.component(high if flags[select] else low, flags)

    x = y = z = w = 0
    for rst, d in seq:
        a, b, c, e, f, g, h = (bool(d & (256 << i)) for i in range(7))
        if rst:
            x = y = z = w = 0
        elif obj == 'pwm':
            load = gate(0, dict(wrap=x == 15, request=a, lockout=b, immediate=c))
            pulse = gate(1, dict(invert=e, below=x < y, inhibit=f, boost=g))
            x, y, z, w = (x+1) % 16, d & 15 if load else y, pulse, (w + (pulse != z)) % 128
        else:
            store = gate(0, dict(scrub=a, damaged=b, locked=c, cpu_req=e))
            hazard = store and bool(d & 16) == bool(d & 32)
            capture = gate(1, dict(hazard=hazard, snoop=f, dma_req=g, read_en=h))
            if capture:
                z = d & 15 if hazard else y if d & 32 else x
                w = (w + hazard) % 16
            if store:
                if d & 16:
                    y = d & 15
                else:
                    x = d & 15
        if obj == 'pwm':
            yield w << 9 | z << 8 | x << 4 | y
        else:
            yield w << 12 | z << 8 | y << 4 | x


class NewStructures(unittest.TestCase):
    def test_no_renamed_label_overlap(self):
        training = [boundary.canonical(oracle.rule(line)[1]) for row in tasks.training()['unique']
                    for line in row['prompt'].splitlines()[2:4]]
        self.assertEqual(len(training), 128)
        labels = set()
        for t in exotic.systems():
            self.assertTrue(whole.permitted(t['good']))
            for name, parts in zip(t['names'], t['rules'], strict=True):
                for layout in ('plain', 'rows'):
                    self.assertEqual(oracle.rule(tasks.instruction(name, parts, layout)), (name, parts))
                select, high, low = parts
                self.assertTrue(re.fullmatch(oracle.IDENT, select))
                arms = [set(re.findall(oracle.IDENT, x)) for x in (high, low)]
                self.assertEqual([len(a) for a in arms], [2, 2])
                self.assertEqual(len(arms[0] & arms[1]), 1)
                labels.add(boundary.canonical(tuple(parts)))
        self.assertEqual(len(labels), 8)
        self.assertFalse(labels & set(training))

    def test_reachable_inputs_and_distinguishable_versions(self):
        for obj, spec in exotic._DESIGNS.items():
            choices = []
            for gate in spec.gates:
                options = [exotic._parts(x) for x in (gate.first.rhs, gate.second.rhs, gate.fault)]
                vocab = [set(re.findall(oracle.IDENT, ' '.join(parts))) for parts in options]
                self.assertEqual(vocab[0], vocab[1])
                self.assertEqual(vocab[1], vocab[2])
                tables = [tuple(oracle.expected(sorted(vocab[0]), parts)) for parts in options]
                self.assertEqual(len(set(tables)), 3)
                choices.append(options)
            for seed in exotic._SEEDS:
                traces = set()
                for i, j in product(range(3), repeat=2):
                    coverage = [set(), set()]
                    seq = exotic._stimulus(obj, seed)
                    output = tuple(_registers(obj, seq, (choices[0][i], choices[1][j]), coverage))
                    traces.add(output)
                    if i == j and i < 2:
                        self.assertEqual(output, exotic._truth(obj, i, seed))
                        self.assertEqual([len(s) for s in coverage], [16, 16])
                self.assertEqual(len(traces), 9)

    def test_event_examples(self):
        # A concurrent update changes next cycle's duty, not the sampled compare.
        seq = [(1, 65535), (0, 0x502), (0, 0), (0, 0)]
        self.assertEqual(list(exotic._pwm(0, seq)), [0, 0x12, 0x322, 0x432])
        # Store + read of one bank forwards, reading the other bank must not.
        seq = [(1, 65535), (0, 0x3805), (0, 0x6816), (0, 0x6020)]
        self.assertEqual(list(exotic._bank_pair(0, seq)), [0, 0x1505, 0x1565, 0x1665])
