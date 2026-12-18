import unittest

from research.phase_ii import study,design


class Study(unittest.TestCase):
    def test_pilot(self):
        rows=study.review(study.ROOT/'pilot')
        self.assertEqual([sum(x[k] for x in rows) for k in
                          ('starts','requests','actions','tests','tokens','submitted','reward',
                           'submitted_untested','repair_opportunity_chain')],
                         [8,79,87,22,348718,8,5,1,0])
        r,=[r for r in rows if r['trial']=='pilot-03-01']
        self.assertTrue(r['restored_public_pass'] and r['regression_observed'])
        self.assertFalse(r['tested_after_change'])
        self.assertEqual(study.paired(rows)['success']['interaction'],-0.5)
        with self.assertRaises(ValueError):
            study.paired(rows[1:])

    def test_attention_to_byte_identity(self):
        row=study.v.read(study.ROOT/'pilot/pilot-03-01.json')
        row['submission']+=' '
        with self.assertRaises(ValueError):
            study.replay(row)

    def test_order(self):
        rows,_=study.load()
        plan=design.blocks(rows)
        self.assertEqual(len(plan),32)
        for batch in range(4):
            self.assertEqual(sorted(r['arm'] for r in plan[8*batch:8*(batch+1)]),list('AABBCCDD'))
        for item in study.buckets(plan,'condition').values():
            self.assertEqual(set(r['arm'] for r in item),set('ABCD'))
