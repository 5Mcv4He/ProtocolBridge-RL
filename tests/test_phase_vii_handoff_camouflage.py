import json
import os
import re
import unittest

from research.phase_vii.generalization import handoff as h, handoff_camouflage as c, handoff_sources as s


class HandoffCamouflage(unittest.TestCase):
    def test_only_faults_change(self):
        rows = c.systems()
        self.assertEqual(len(rows), 8)
        drafts = set()
        for row, original in zip(rows, s.systems(), strict=True):
            self.assertEqual(dict(original, errors=row["errors"]), row)
            clean = h.lines(row["good"], row["names"])
            damaged = []
            for line, name, fault, old in zip(clean, row["names"], row["errors"], original["errors"], strict=True):
                stmt = f"assign {name} = {fault};"
                self.assertNotEqual(stmt, line)
                self.assertNotEqual(fault, old)
                self.assertEqual(re.findall(r"[a-z_]+", line), re.findall(r"[a-z_]+", stmt))
                damaged.append(stmt)
            drafts.add(h.edit(row["good"], row["names"], "\n".join(damaged)))
        self.assertNotIn(None, drafts)
        self.assertEqual(len(drafts), 7)

    def test_signal_shortcut_and_template_overlap(self):
        audit = c.shortcut()
        self.assertEqual(json.loads(json.dumps(audit)), audit)
        blind, hidden = (audit["panels"][p] for p in ("blind", "camouflage"))
        self.assertEqual(blind["raw"]["correct"], 120)
        self.assertEqual(blind["trimmed"]["exact_masks"], 64)
        self.assertEqual(hidden["trimmed"], dict(bits=128, correct=64, damaged=64, detected=0,
                                                 tasks=64, exact_masks=16))
        self.assertEqual(audit["damaged_only"]["blind"]["trimmed"]["exact_masks"], 48)
        self.assertEqual(audit["damaged_only"]["camouflage"]["trimmed"],
                         dict(bits=96, correct=32, damaged=64, detected=0, tasks=48, exact_masks=0))
        self.assertEqual({k: r["matched"] for k, r in audit["templates"].items()},
                         dict(first=6, second=13, balanced=13, union=14))

    @unittest.skipUnless(os.environ.get("IV"), "Icarus prefix required")
    def test_both_traces_separate_hybrids(self):
        results = c.controls()
        self.assertEqual(len(results), 72)
        self.assertEqual(json.loads(json.dumps(results)), results)
        for task in c.systems():
            rows = [r for r in results if (r["obj"], r["version"]) == (task["obj"], task["version"])]
            self.assertEqual(sorted(r["mask"] for r in rows if r["mask"] is not None), [0, 1, 2, 3])
            for k in (0, 1):
                self.assertEqual(len({r["traces"][k] for r in rows}), 9)
                for r in rows:
                    self.assertEqual(r["errors"][k] == 0, r["mask"] == 0)
