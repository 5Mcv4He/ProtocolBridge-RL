"""Cross-check the event oracles without the hardware simulator, then qualify RTL."""
from itertools import product
import json
import os
import re
import unittest

from research.phase_viii import reserve as r


_PINS = dict(stuff_tx="fresh takeover sync_word step hold tick",
             watchdog="unlocked pet start debug fast beat sleep_mode",
             frame_xor="cpu_mode cpu_write rx_valid parity_bad force_close boundary link_err",
             stepper="manual jog_up brake pos_edge homing follow_down manual_down")


def _mux(expr, levels):
    selector, yes, no = r._parts(expr)
    tokens = (yes if levels[selector] else no).split()
    values = [levels[k.lstrip('!')] != k.startswith('!') for k in tokens[::2]]
    if len(tokens) == 1:
        return values[0]
    if len(tokens) == 3 and tokens[1] in ('||', '&&'):
        return (all if tokens[1] == '&&' else any)(values)
    raise AssertionError(expr)


def _registers(obj, seq, pair):
    """Step each candidate from the textual rules using the RTL register layout."""
    pins = _PINS[obj].split()
    x = y = z = w = 0
    for rst, data in seq:
        levels = {name: bool(data & (256 << i)) for i, name in enumerate(pins)}
        levels.update(idle=x == 0, tail=x == 1, urgent=x <= 3, empty=not z, at_zero=x == 0)
        a, b = [_mux(g, levels) for g in pair]
        if rst:
            x = y = z = w = 0
        elif obj == "stuff_tx":
            if a:
                x, y, z, w = 8, data & 255, 0, 0
            elif b and x:
                if z == 5:
                    w = z = 0
                else:
                    w = y >> 7
                    z = z + 1 if w else 0
                    x, y = x - 1, (2*y) % 256
        elif obj == "watchdog":
            if a:
                x = data & 255
            elif b and x:
                y = (y + (x == 1)) % 256
                x -= 1
        elif obj == "frame_xor":
            if b:
                y, x, z = x, data & 255 if a else 0, int(a)
            elif a:
                x ^= data & 255
                z = 1
        elif a and b:
            y = (y + 1) % 64
        elif (a and x == 15) or (b and x == 0):
            z = (z + 1) % 64
        elif a or b:
            x += 1 if a else -1
        if obj == 'stepper':
            yield z << 10 | y << 4 | x
        elif obj == 'stuff_tx':
            yield z << 13 | w << 12 | x << 8 | y
        else:
            yield y << 8 | x


class HeldModules(unittest.TestCase):
    def test_pairing_and_ambiguity(self):
        self.assertEqual(len(r.systems()), 8)
        drafts = {}
        for row in r.systems():
            obj = row['obj']
            design = r._DESIGNS[obj]
            draft = r._source(design, row['errors'])
            self.assertEqual(drafts.setdefault(obj, draft), draft)
            self.assertTrue(r.whole.permitted(draft))
            self.assertTrue(r.whole.permitted(row['good']))
            for gate, parts in zip(design.gates, row['rules'], strict=True):
                self.assertEqual(parts, r._parts(gate.rule(row['version']).rhs))
                names = set(re.findall(r'\w+', gate.fault))
                self.assertEqual(len(names), 4)
                tables = []
                for expr in (gate.fault, gate.first.rhs, gate.second.rhs):
                    self.assertEqual(set(re.findall(r'\w+', expr)), names)
                    tables.append(tuple(_mux(expr, dict(zip(sorted(names), bits, strict=True)))
                                        for bits in product((False, True), repeat=4)))
                self.assertEqual(len(set(tables)), 3)
                for rule in (gate.first, gate.second):
                    self.assertTrue(names | {gate.name} <= set(re.findall(r'\w+', rule.clause)))

    def test_controls_without_simulator(self):
        for obj, design in r._DESIGNS.items():
            choices = [(g.first.rhs, g.second.rhs, g.fault) for g in design.gates]
            for seed in r._SEEDS:
                seq = r._stimulus(obj, seed)
                observations = {(i, j): tuple(_registers(obj, seq, (choices[0][i], choices[1][j])))
                                for i, j in product(range(3), repeat=2)}
                self.assertEqual(len(set(observations.values())), 9)
                for v in (0, 1):
                    self.assertEqual(observations[v, v], r._truth(obj, v, seed))

    def test_handworked_boundaries(self):
        init = [(1, 65535)]
        # A stuffed zero after five ones consumes no payload.
        seq = init + [(0, 0x5FF)] + [(0, 0x2800)] * 6
        self.assertEqual(list(r._stuff_tx(0, seq))[-2:], [0xB3E0, 0x03E0])
        # Reload on the expiry edge wins, the next elapsed edge counts an expiry.
        seq = init + [(0, x) for x in (0x701, 0x1701, 0x1000, 0x1000)]
        self.assertEqual(list(r._watchdog(1, seq)), [0, 1, 1, 256, 256])
        # A frame with XOR zero is still a frame. Simultaneous bytes start the next one.
        seq = init + [(0, x) for x in (0x401, 0x2402, 0x402, 0x1000)]
        self.assertEqual(list(r._frame_xor(0, seq)), [0, 1, 0x102, 0x100, 0])
        # Command collisions count even at the lower mechanical stop.
        seq = init + [(0, x) for x in (0x4800, 0x4000, 0x0800, 0x1000)]
        self.assertEqual(list(r._stepper(0, seq)), [0, 16, 1040, 1041, 1040])

    @unittest.skipUnless(os.environ.get('IV'), 'Icarus prefix required')
    def test_rtl_controls(self):
        cases = r.controls()
        self.assertEqual(json.loads(json.dumps(cases)), cases)
        self.assertEqual(len(cases), 80)
        self.assertEqual(sum(x['category'] == 'pass' for x in cases), 16)
        self.assertEqual(len(set(x['sha'] for x in cases)), 44)
