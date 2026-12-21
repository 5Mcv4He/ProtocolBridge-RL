from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import catalog as c


class CatalogTests(unittest.TestCase):
    def test_distinct_units(self):
        entries = list(c.select('comprehensive'))
        self.assertEqual(len(entries),1091)
        self.assertEqual(len(set(r['config'] for r in entries)),1091)
        self.assertEqual(len(set(r['family'] for r in entries)),31)
        self.assertEqual(len(set(r['domain'] for r in entries)),22)
        self.assertEqual({r['config'] for r in c.select()},
                         {r['config'] for r in c.suite.roster()})
        self.assertEqual({r['key'] for r in c.select('quick')},
                         {r['key'] for r in c.suite.roster(True)})
        clk = [x for x in entries if x['kind']=='clocked']
        self.assertEqual(len(clk),620)
        self.assertEqual(len(set(x['task'] for x in clk)),124)
        self.assertEqual(set(Counter((x['family'],x['mode']) for x in clk).values()),{10})

    def test_production_requires_reviewed_examples(self):
        with self.assertRaises(ValueError):
            list(c.select('production'))
        cfg = next(x['config'] for x in c.select('research') if not x['standard'])
        stats = {cfg:dict(reviewed=3,review_files=1)}
        self.assertEqual(len(list(c.select('production',stats))),1)
        stats[cfg]['review_files'] = 0
        self.assertEqual(list(c.select('production',stats)),[])

    def test_export_rejects_drift(self):
        r = next(c.select('research',bank='diagnosis'))
        with TemporaryDirectory() as td:
            out = Path(td)/'start'
            with self.assertRaises(ValueError):
                c.operate(dict(r,initial='a'*64),out)
            c.operate(r,out)
            self.assertEqual({p.name for p in out.iterdir()},{'stimulus.json','spec.md'})
            with self.assertRaises(ValueError):
                c.operate(r,out)
