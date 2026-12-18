import json
from unittest import TestCase

from research.phase_iv import atpg_gate as gate
from task_families.pin_atpg import design as c, verify


class ManufacturingTests(TestCase):
    def test_rebuild(self):
        d = gate.v.read(gate.ROOT/'atpg.json')
        self.assertEqual(gate.audit(d)['industrial']['jobs'],40)
        d['industrial'][2]['detected'] = 0
        with self.assertRaises(ValueError):
            gate.audit(d)

    def test_coverage_is_not_enough(self):
        for p in c.targets():
            self.assertEqual(len(c.optimum(p)),gate.minimum(p))
            good = verify.parse(p,verify.encode(p,'good'))
            wrong = verify.parse(p,verify.encode(p,'expected'))
            self.assertEqual(verify.evaluate(p,wrong),('transition_mismatch',1,c.full(p)))
            self.assertEqual(verify.evaluate(p,good[::-1]),('pass',0,c.full(p)))
            self.assertEqual(verify.evaluate(p,good+good[:1]),('insufficient_detection',0,c.full(p)))
            for i in range(len(good)):
                self.assertNotEqual(verify.evaluate(p,good[:i]+good[i+1:])[2],c.full(p))
            for x,y in good:
                for i,site in enumerate(p.sites):
                    self.assertEqual(bool(c.masks(p)[x] & (1<<i)),p.read(x,site)!=y)

    def test_public_inputs(self):
        p = next(c.targets())
        for obj in [[],[1],{'a':0},['0000 xxx'],['0000 000\n'],['0000 000']*65]:
            self.assertIsNone(verify.parse(p,json.dumps(obj)))
        with self.assertRaises(ValueError):
            verify.stil.emit(p.pins,p.outputs,[('0000','0X0')])
        with self.assertRaises(ValueError):
            gate.summary('Error: bad STIL')
