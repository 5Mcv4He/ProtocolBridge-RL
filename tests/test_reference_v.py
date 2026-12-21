import unittest
from collections import Counter
from research.phase_iv6.coverage import read
from research.phase_v import continuity,reference


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.active,cls.costs = reference.load()

    def test_five_independent_positions(self):
        self.assertEqual(Counter(Counter(r['config'] for r in self.raw).values()),{5:122})
        self.assertEqual(Counter(r['reward'] for r in self.raw),{1:310,0:239,None:61})
        self.assertEqual(Counter(r['reward'] for r in self.active),{1:308,0:241,None:61})
        self.assertEqual(Counter(r['reward'] for r in self.active if r['quick']),{1:44,0:31,None:5})
        for field,n in [('reviewed',609),('submitted',562),('repair',77),
                        ('tokens',17900763),('requests',4905)]:
            self.assertEqual(sum(r[field] for r in self.active),n)
        self.assertEqual(len({r['config'] for r in self.active if r['reward']==1}),92)

    def test_no_replacement(self):
        job, = continuity.enroll(self.raw)
        self.assertNotIn(job[1]['trial'],{r['trial'] for r in self.raw})
        with self.assertRaises(ValueError):
            continuity.enroll([dict(r,interrupted=False) for r in self.raw])

    def test_review_scope(self):
        checks = list(read(reference.suite.ROOT/'formal-priority.jsonl'))
        self.assertEqual(len(checks),35)
        for changed in (checks[:-1],checks+checks[:1],[dict(checks[0],source='0'*64)]+checks[1:]):
            with self.assertRaises(ValueError):
                list(reference.paired(self.raw,changed))
