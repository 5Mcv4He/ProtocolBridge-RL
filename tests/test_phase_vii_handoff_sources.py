import json
import os
import re
import unittest
from unittest.mock import patch

from research.phase_vii.generalization import handoff_sources as h


class HandoffSources(unittest.TestCase):
    def test_pairs_share_only_the_damaged_module(self):
        rows = h.systems()
        self.assertEqual(len(rows), 8)
        drafts = {}
        for row in rows:
            obj, version = row["obj"], row["version"]
            src = row["good"]
            self.assertTrue(src.startswith(h.whole.HEADER + "\n"))
            self.assertLess(len(src), 1100)
            self.assertTrue(h.whole.permitted(src))
            self.assertEqual(len(set(row["names"])), 2)
            for name, error, clause in zip(row["names"], row["errors"], row["clauses"], strict=True):
                pattern = rf"^assign {name} = ([^;\n]+);$"
                rhs, = re.findall(pattern, src, re.M)
                for expr in (rhs, error):
                    self.assertRegex(expr, r"^(?:[a-z_]+|[ !()]|&&|\|\|)+$")
                    self.assertIn(len(set(re.findall(r"[a-z_]+", expr))), range(2, 5))
                self.assertIn(name, clause)
                self.assertNotIn(rhs, clause)
                self.assertNotEqual(rhs, error)
                src = re.sub(pattern, f"assign {name} = {error};", src, flags=re.M)
            drafts[obj, version] = src
        self.assertEqual(len(set(drafts.values())), 4)
        for obj in ("spill", "fetch", "credit", "arbiter"):
            self.assertEqual(drafts[obj, 0], drafts[obj, 1])
            a, b = (h._stimulus(obj, seed) for seed in h._SEEDS)
            self.assertNotEqual(a, b)

    def test_hand_worked_conflicts(self):
        samples = {
            "spill": ([0x325, 0x30C], [0x9280, 0xC625], [0x4025, 0x400C]),
            "fetch": ([0x101, 0x702, 0x200], [0x8200, 0, 0], [0x8200, 0x8409, 0x0012]),
            "credit": ([0x600, 0xD55], [0, 0x0018], [1, 0x5500]),
            "arbiter": ([0x700, 0x700], [0xC080, 0x4081], [0x4001, 0x4002]),
        }
        for obj, (inputs, first, second) in samples.items():
            seq = [(1, 65535)] + [(0, d) for d in inputs] + [(1, 65535)]
            for v, expected in enumerate((first, second)):
                self.assertEqual(list(h._MODELS[obj](v, seq)), [0] + expected + [0], (obj, v))

    def test_invalid_source_and_tool_failures(self):
        self.assertEqual(h.check("spill", 0, "endmodule"), dict(category="invalid", errors=None))
        src = h.systems()[0]["good"] + "\n// tool failure"
        for failure in (FileNotFoundError(), ValueError("unexpected"),
                        ValueError("Incomplete or unknown measurement")):
            with patch.object(h.pins, "simulate", side_effect=failure):
                with self.assertRaises(type(failure)):
                    h.check("spill", 0, src)

    @unittest.skipUnless(os.environ.get("IV"), "Icarus prefix required")
    def test_cached_pass_does_not_hide_missing_toolchain(self):
        src = h.systems()[0]["good"]
        self.assertEqual(h.check("spill", 0, src)["category"], "pass")
        with patch.dict(os.environ):
            del os.environ["IV"]
            with self.assertRaises(KeyError):
                h.check("spill", 0, src)

    @unittest.skipUnless(os.environ.get("IV"), "Icarus prefix required")
    def test_actual_compile_and_unknown_output(self):
        for body in ("assign y = ;", "assign y = 16'bx;"):
            src = f"{h.whole.HEADER}\n{body}\nendmodule"
            self.assertEqual(h.check("spill", 0, src), dict(category="compile", errors=None))

    @unittest.skipUnless(os.environ.get("IV"), "Icarus prefix required")
    def test_pin_controls(self):
        results = h.controls()
        self.assertEqual(len(results), 80)
        self.assertEqual(json.loads(json.dumps(results)), results)
        for task in h.systems():
            rows = [r for r in results if (r["obj"], r["version"]) == (task["obj"], task["version"])]
            self.assertEqual(len({r["sha"] for r in rows}), 10)
            self.assertEqual({r["case"] for r in rows if r["category"] == "pass"},
                             {"good_good", "alternative"})
            for k in (0, 1):
                self.assertEqual(len({r["traces"][k] for r in rows}), 9)
                self.assertTrue(all(r["errors"][k] > 0 for r in rows if r["category"] != "pass"))
