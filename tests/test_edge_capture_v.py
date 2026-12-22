import os
from pathlib import Path
from unittest import TestCase,skipUnless
from collections import Counter

from research.phase_v import capture_audit as checks,capture_panel as panel,collector_probe,diagnostic
from research.phase_v.capture_links import constraints


class CaptureTests(TestCase):
    def test_crossed_rules(self):
        entries = panel.index()
        self.assertEqual(entries,{**diagnostic.register(capture=True),**diagnostic.register(collector=True)})
        jobs = [j for _,block in panel.blocks(entries) for j in block]
        self.assertEqual((len(entries),len(set(j['trial'] for j in jobs))),(36,108))
        self.assertEqual(set(Counter(j['config'] for j in jobs).values()),{3})
        self.assertEqual(set(Counter(s['initial'] for _,_,s,p in entries.values()).values()),{2})
        for _,_,slot,p in entries.values():
            self.assertNotIn(slot['task'],p.spec()+p.source(slot['origin']))
            self.assertNotIn(slot['condition'],p.spec())

    def test_exchange_boundary(self):
        history = [(1,0,0,0,0),(0,3,1,2,0),(0,3,3,1,0),(0,3,0,1,1)]
        decide = checks.capture.score.predict
        for p in checks.capture.design.objects():
            if p.family=='queue':
                result = list(decide(p,history))
                self.assertEqual(result[2:],[(1,0,0),(1,1,1)] if p.mode=='prefix'
                                 else [(0,0,0),(3,1,1)])

    def test_host_cancel_and_parity(self):
        for p in collector_probe.collector.design.objects():
            labels,(_,_,n) = collector_probe.pack(p)
            self.assertEqual(len(labels)*(2 if p.observer else 1),n)
            self.assertEqual(collector_probe.CASES['cancel'].result(),(0,0,0,0))
            self.assertEqual(collector_probe.CASES['parity'].result(),(1,0,1,0))

    def test_unobserved_label_is_not_a_confirmed_group(self):
        rows = [dict(family=k,joint=g) for k,g in [('a','x'),('a','y'),('b','y')]]
        matrix = [dict(id='x',families=labels,remaining=['no_second_confirmed_group'])
                  for labels in (['a','b'],['a','c'])]
        merged,unknown = constraints(matrix,rows)
        self.assertTrue(merged['all_labels_join_one'])
        self.assertFalse(unknown['all_labels_join_one'])
        self.assertEqual(unknown['unlinked'],['c'])

    @skipUnless(os.getenv('PB_IV'),'Icarus prefix required')
    def test_simulators(self):
        iv = Path(os.environ['PB_IV'])
        for mod in (panel.capture_wave,panel.collector_wave):
            mod.BANK.audit(iv,True)
        self.assertEqual(len(list(checks.controls(iv))),48)
