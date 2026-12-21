from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import workbench as w


class EntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = list(w.inventory())

    def test_identity(self):
        self.assertEqual(len(self.items),len({r['config'] for r in self.items}))
        self.assertTrue(all(any(i['bank']==name for i in self.items) for name in w.BANKS))

    def test_bound_property(self):
        row = next(x for x in self.items if x['bank']=='properties' and x['slot']['origin']=='phase')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                w.bind(dict(row,activity='implementation'),root/'tamper')
            m,files,g,_ = w.bind(row,root/'input')
            self.assertEqual(set(files),{'spec.md','property.sv'})
            path = files[m['deliverable']]
            for i,(kind,reward) in enumerate([('phase',0),('alternate',1),('design',None)]):
                path.write_bytes(g.c.source(kind).encode())
                result = w.evaluate(row,path,root/str(i))
                self.assertEqual(result['reward'],reward)
                with self.assertRaises(ValueError):
                    w.evaluate(row,path,root/str(i))

    def test_repair_pairs(self):
        repair = [r['slot'] for r in self.items if r['bank']=='repair']
        self.assertEqual(len(repair),26)
        self.assertEqual(len({s['parent_trial'] for s in repair}),13)
        for s,t in zip(repair[::2],repair[1::2]):
            for k in ('parent_trial','task','limits','initial','verifier','feedback'):
                self.assertEqual(s[k],t[k])
            self.assertNotEqual(s['spec'],t['spec'])

    def test_confirmed_public_gap(self):
        from research.phase_v import collision
        collision.confirmation()
        with self.assertRaises(ValueError):
            collision.verify({},dict(status='counterexample',index=2,expected='1',actual='0'))

    def test_reproduce_two_distinct_missed_assertions(self):
        from research.phase_v import collision,property_review,research
        slots = {s['trial']:s for _,pairs in research.blocks(w.BANKS['properties'],1)
                 for _,s in pairs}
        for trial,src in [(collision.TRIAL,collision.SOURCE),
                          ('properties-round1-022','(complete && strobed) |=> (!hw_set || !clear);')]:
            slot = slots[trial]
            proof = property_review.evidence(slot,src)
            self.assertNotEqual(proof['expected'],proof['observed'])
            with self.assertRaises(ValueError):
                property_review.evidence(slot,src.replace('|=>','|->').replace('(hw_set','(!hw_set'))
            with self.assertRaises(ValueError):
                property_review.evidence(dict(slot,spec='0'*64),src)
