import unittest
from task_families.cone_repair import design as d,score,verify


class ConeTest(unittest.TestCase):
    def test_arithmetic_edges(self):
        c = d.Cone(d.FIR,'edge')
        # -10 / 4 is a negative tie to -2. The fifth bit is not a sign bit.
        for word,expected in ((0xe00,14),(0xa00,8),(0x870,24),(0x787,23),(0x000,0)):
            self.assertEqual(score.expected(c,word),expected)

    def test_fold_zero_and_bit_order(self):
        for m,codes in zip(d.BIT,((16,1),(8,7),(8,16),(16,1)),strict=True):
            c = d.Cone(d.FOLD,m)
            self.assertEqual(tuple(score.expected(c,i) for i in [0,128]),codes)

    def test_finite_truth_tables(self):
        for c in d.objects():
            tables = []
            for role in score.STAGES:
                _,data,n = score.material(c,role)
                table = {int(s[:-5],2):int(s[-5:],2) for s in data.splitlines()}
                self.assertEqual(set(table),set(range(1<<c.width)))
                self.assertEqual(len(table),n)
                tables.append(table)
            self.assertTrue(all(t==tables[0] for t in tables))

    def test_reject_state(self):
        c = d.Cone(d.FOLD,'population')
        self.assertEqual(verify.Grade(c).policy(c.header+'always_ff @(posedge data[0]) result<=1; endmodule'),
                         'sequential')

    def test_qualified_controls_and_tamper(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from research.phase_iv6.coverage import read,freeze
        from research.phase_v.cones_entry import CONES
        self.assertEqual(len(list(CONES.catalog())),40)
        opened,industrial = CONES.receipts()
        with TemporaryDirectory() as d:
            damaged = Path(d)/'altered.jsonl'
            rows = list(read(industrial))
            rows[0]['proof']['passing_points'] = 4
            freeze(damaged,rows)
            with self.assertRaises(ValueError):
                CONES.engine.audit(opened,damaged)
