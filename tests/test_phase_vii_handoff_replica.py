import ast
from functools import lru_cache
from itertools import product
import json
import os
import re
import unittest

from research.phase_vii.generalization import handoff as h, handoff_replica as r, handoff_training as tr


@lru_cache(None)
def _predicate(rhs):
    """Tiny Boolean interpreter for the fixed labels, independent of Icarus."""
    expr = rhs.replace("!", " not ").replace("&&", " and ").replace("||", " or ").strip()

    def read(node, bits):
        if isinstance(node, ast.Name):
            return bits[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not read(node.operand, bits)
        if isinstance(node, ast.BoolOp):
            op = all if isinstance(node.op, ast.And) else any
            return op(read(child, bits) for child in node.values)
        raise AssertionError(node)

    root = ast.parse(expr, mode="eval").body
    return lambda bits: read(root, bits)


def _weight(rhs):
    names = sorted(set(re.findall(r"\w+", rhs)))
    assert len(names) <= 4
    return sum(_predicate(rhs)(dict(zip(names, bits))) for bits in product((False, True), repeat=4))


def _logic(obj, seq, first, second):
    """Check event-model agreement and coverage before running the real HDL tests."""
    a, b = _predicate(first), _predicate(second)
    names = ("trip armed inject ack safe service" if obj == "alarm"
             else "level up_sel down_sel strobe timeout gate sync").split()
    state = False
    hi = lo = 0
    for rst, d in seq:
        pins = {name: bool(d & (256 << i)) for i, name in enumerate(names)}
        if rst:
            state = False
            hi = lo = 0
        elif obj == "alarm":
            pins["latched"] = state
            if a(pins):
                state, hi, lo = True, (hi + 1) % 128, d & 255
            elif b(pins):
                state, lo = False, 0
        else:
            pins["rose"], pins["fell"] = pins["level"] and not state, state and not pins["level"]
            state = pins["level"]
            hi, lo = (lo, int(a(pins))) if b(pins) else (hi, (lo + a(pins)) % 256)
        yield ((state and obj == "alarm") << 15) | (hi << 8) | lo


class HandoffReplica(unittest.TestCase):
    def test_no_training_template_or_signal_set_clue(self):
        train = list(h.training().values()) + list(tr.generate(balanced=True)[0].values())
        weights = {_weight(line.split(" = ")[1][:-1])
                   for batch in train for row in batch for line in row["answer"].splitlines()}
        weights |= {16 - n for n in weights}
        self.assertEqual(len(r.systems()), 4)
        starts = {}
        for row in r.systems():
            design = r._DESIGNS[row["obj"]]
            draft = r._source(design, row["errors"])
            self.assertEqual(starts.setdefault(row["obj"], draft), draft)
            self.assertLess(len(row["good"]), 1100)
            self.assertTrue(r.whole.permitted(row["good"]))
            self.assertTrue(r.whole.permitted(draft))
            for gate in design.gates:
                rule = gate.rule(row["version"])
                names = sorted(set(re.findall(r"\w+", rule.rhs)))
                self.assertEqual(len(names), 4)
                self.assertEqual(names, sorted(set(re.findall(r"\w+", gate.fault))))
                self.assertTrue(set(names + [gate.name]) <= set(re.findall(r"\w+", rule.clause)))
                # Input permutations and polarity flips preserve the number of ones.
                self.assertNotIn(_weight(rule.rhs), weights)
                for bits in product((False, True), repeat=4):
                    inputs = dict(zip(names, bits, strict=True))
                    self.assertEqual(_predicate(rule.rhs)(inputs), _predicate(rule.alternative)(inputs))

    def test_event_model_and_directed_coverage(self):
        for obj, design in r._DESIGNS.items():
            choices = [(g.first.rhs, g.second.rhs, g.fault) for g in design.gates]
            for seed in r._SEEDS:
                seq = r._stimulus(obj, seed)
                traces = {(i, j): tuple(_logic(obj, seq, choices[0][i], choices[1][j]))
                          for i, j in product(range(3), repeat=2)}
                self.assertEqual(len(set(traces.values())), 9)
                for v in (0, 1):
                    self.assertEqual(r._truth(obj, v, seed), traces[v, v])

    def test_boundary_examples(self):
        # A repeated trip versus a synthetic event while the first cause is latched.
        seq = [(1, 65535), (0, 0x301), (0, 0x302), (0, 0x403), (0, 0x2000)]
        self.assertEqual(list(r._alarm(0, seq)), [0, 0x8101, 0x8202, 0x8202, 0x8202])
        self.assertEqual(list(r._alarm(1, seq)), [0, 0x8101, 0x8101, 0x8203, 0x0200])
        # The edge at a window boundary belongs to the new interval.
        seq = [(1, 65535), (0, 0x300), (0, 0x2C00), (0, 0x4100)]
        self.assertEqual(list(r._edge_meter(0, seq)), [0, 1, 257, 257])
        self.assertEqual(list(r._edge_meter(1, seq)), [0, 0, 0, 1])
        self.assertEqual(r.check("alarm", 0, "endmodule"), dict(category="invalid", errors=None))

    @unittest.skipUnless(os.environ.get("IV"), "Icarus prefix required")
    def test_independent_rtl_controls(self):
        rows = r.controls()
        self.assertEqual(json.loads(json.dumps(rows)), rows)
        self.assertEqual(len(rows), 40)
        self.assertEqual(sum(row["category"] == "pass" for row in rows), 8)
        for task in r.systems():
            subset = [x for x in rows if (x["obj"], x["version"]) == (task["obj"], task["version"])]
            self.assertEqual(len({x["sha"] for x in subset}), 10)
            for k in (0, 1):
                self.assertEqual(len({x["traces"][k] for x in subset}), 9)
