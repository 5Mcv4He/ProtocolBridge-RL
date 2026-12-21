from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import reset_pairs as pairs,workbench,research


class ResetTrials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = workbench.BANKS['reset']
        cls.entries = list(cls.bank.catalog())

    def test_shared(self):
        self.assertEqual(len(self.entries),120)
        self.assertEqual(len({s['initial'] for _,s,_ in self.entries}),60)
        trials = [s for _,rows in research.blocks(self.bank,3) for i,s in rows]
        self.assertEqual(len({s['trial'] for s in trials}),360)
        self.assertEqual(set(Counter(s['condition'] for s in trials).values()),{3})
        for (_,s,c),(_,t,d) in zip(self.entries[::2],self.entries[1::2],strict=True):
            self.assertEqual(c.src,d.src)
            self.assertTrue(d.text.startswith(c.text+'Public reset probe'))
            for k in s.keys()-{'arm','condition','spec'}:
                self.assertEqual(s[k],t[k])
            self.assertNotEqual(s['condition'],t['condition'])

    def test_bind(self):
        _,s,c = self.entries[1]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _,files,g,_ = self.bank.bind(dict(s,trial='probe'),root/'case')
            self.assertEqual(files['target.sv'].read_bytes(),c.src.encode())
            self.assertEqual(g.c.name,s['task'])
            with self.assertRaises(ValueError):
                self.bank.bind(dict(s,parent_trial='another'),root/'bad')

    def test_gate(self):
        self.assertEqual(pairs.digest(pairs.GATE),pairs.CONTROL)
        rows = list(pairs.read(pairs.GATE))
        self.assertEqual(Counter(x['reset']['status'] for x in rows),{'pass':70,'counterexample':60})
        self.assertTrue(all(x['reset']['status']==x['terminal']['status'] for x in rows))
