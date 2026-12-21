from collections import Counter
from unittest import TestCase

from research.phase_iv6.coverage import read
from research.phase_v import scaffolding as a


class InitialState(TestCase):
    def test_registers(self):
        expected = [dict(task=k,configs=c) for k,c in a.aligned()]
        self.assertEqual(expected,list(read(a.PANEL)))
        results = list(read(a.CONTROLS))
        self.assertEqual(len(results),72)
        for i,s,p in a.DECLARATIONS.catalog():
            rows = [x for x in results if x['config']==i['config']]
            self.assertEqual(Counter(x['reward'] for x in rows),{0:2,1:1})
            self.assertEqual(rows[0]['source'],s['initial'])
            src = p.start[len(p.c.header):]
            self.assertNotIn('=',src)
            self.assertNotIn('always',src)
            self.assertTrue(src.endswith('endmodule\n'))

    def test_unsupported_role(self):
        for b in a.SOURCES:
            obs = next(c for c in b.engine.design.objects() if c.observer)
            with self.assertRaises(ValueError):
                a.declarations(obs)
