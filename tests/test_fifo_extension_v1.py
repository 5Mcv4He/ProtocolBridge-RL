import unittest
from task_families.fifo_extension_v1 import task, minimum


class Prefix(unittest.TestCase):
    def test_real_origins(self):
        groups,_,deps,z = task.lineage()
        plan = task.read(task.PLAN)
        self.assertEqual(plan['sources'],deps)
        a,b = (groups[key][2] for key in ('collision','distinct'))
        self.assertEqual(a[:3],b[:3])
        self.assertEqual((a[3],b[3]),([3,13,10],[3,10,10]))
        for label,(_,_,prefix) in groups.items():
            expected = 4 if label=='collision' else 3
            self.assertEqual(len(task.witness(prefix)),expected)
            cases = task.controls(prefix)
            counts = [len(set(task.signature(z['contract'],rows))) for _,rows,_ in cases]
            self.assertEqual(counts,[2,5,4,5,5])
            self.assertEqual(cases[4][1][:4]==prefix,False)
            self.assertTrue(all(rows[:4]==prefix for _,rows,_ in cases[:4]))

    def test_equality_classes(self):
        # The faulty pop-only comparator can see the otherwise unused incoming pin.
        prefix = [[1,0,0],[1,1,0],[1,2,0],[3,3,0]]
        rows = list(minimum.alphabet(prefix))
        for row in ([2,4,4],[2,4,5],[2,1,4],[2,4,1],[4,0,0]):
            self.assertIn(row,rows)
        self.assertNotIn([2,4,6],rows)
