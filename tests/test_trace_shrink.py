import json
from unittest import TestCase

from research.phase_iii import shrink_study as ss
from research.phase_iii import suite


class ShrinkTest(TestCase):
    def test_order(self):
        for task in ss.s.inventory().values():
            for bad in (b'[]',b'[1,true]',b'[1,2.0]',b'[0]',b'[2,1]',b'[1,1]',
                        b'[256]',b'[1]'+b' '*254, b'[1,"2"]', b'\xff'):
                self.assertIsNone(task.parse(bad))
            self.assertEqual(task.parse(b'[1,2]'),(1,2))
            self.assertEqual(task.result(task.parse(task.start().encode())),'long')
            self.assertEqual(task.result((1,)),'collision')
            self.assertTrue(any(task.result(idx)=='pass' for idx in task.domain))

    def test_certificate(self):
        census,rows = [[json.loads(s) for s in (ss.ROOT/('shrink-'+name+'.jsonl')).read_text().splitlines()]
                       for name in ('census','controls')]
        ss.controls(census,rows)
        with self.assertRaises(ValueError):
            ss.controls([dict(census[0],minimum=1),*census[1:]],rows)
        with self.assertRaises(ValueError):
            ss.controls(census,rows[:-1])
        self.assertEqual(sum(t.minimum!=len(ss.s.red.seeds()[t.case.name]['language'][0])
                             for t in ss.s.inventory().values()),3)

    def test_factorial(self):
        cases = list(suite.choices(['shrink-study']))
        self.assertEqual(len({x['task'] for x in cases}),20)
        self.assertEqual(len({x['base_condition'] for x in cases}),40)
        self.assertEqual(len(cases),80)
        self.assertTrue(all(x['sessions']==2 for x in cases))
