from random import Random
from unittest import TestCase
from task_families.edge_contracts import score, design
from task_families.edge_contracts.verify import EdgeGrade
from research.phase_iv6 import edges


class EdgeCases(TestCase):
    def test_limits_and_starts(self):
        conditions = list(edges.catalog())
        self.assertEqual(len({s['condition'] for s,_,_,_ in conditions}),40)
        for slot,spec,src,p in conditions:
            g = EdgeGrade(p)
            self.assertIsNone(g.policy(src))
            self.assertTrue(g.policy(src.replace('endmodule','initial $finish; endmodule')))
            self.assertTrue(g.policy(src.replace('rst_n','reset',1)))
            self.assertNotIn(src.strip(),spec)

    def test_scoreboard_does_not_change_traffic(self):
        for family in design.FAMILIES:
            p = design.Contract(family)
            q = design.Contract(family,True)
            seen = set()
            for role in edges.STAGES:
                _,drive,n = score.material(p,role)
                _,observed,count = score.material(q,role)
                self.assertEqual(count,2*n)
                self.assertEqual(drive.splitlines(),observed.splitlines()[:n])
                seen.add(drive)
                w = sum(x for x,k in q.outputs)
                masks = set()
                for before,after in zip(drive.splitlines(),observed.splitlines()[n:],strict=True):
                    self.assertEqual(before[:-w-1],after[:-w-1])
                    delta = int(before[-w-1:-1],2)^int(after[-w-1:-1],2)
                    masks.add(delta)
                    self.assertEqual(bool(delta),after[-1]=='1')
                self.assertTrue({0,*[1<<k for k in range(w)]}<=masks)
            self.assertEqual(len(seen),3)

    def test_wrap(self):
        samples = list(score.timestamp(Random(1),0))
        self.assertEqual([(x>>1)&4095 for _,x in samples[4096:4099]],[4095,0,1])
        self.assertEqual([x&1 for _,x in samples[1:5]],[0,0,1,1])

    def test_unaligned_rows(self):
        values = list(score.dma(Random(2),0))
        self.assertEqual([values[i][1]>>5&4095 for i in (1,2,3,5,7)],[4093,4093,18,39,60])
        self.assertEqual(values[9][1],1)
        self.assertEqual(values[11][1],0)

    def test_rounding(self):
        values = list(score.fir(Random(3),0))
        for x,expected,clip in [(2,2,0),(6,8,0),(-2,-2,0),(-6,-8,0),(127,127,1),(-128,-128,1)]:
            self.assertEqual(values[(x%256)*4+1][1],512+(expected%256)*2+clip)

    def test_mapping_and_logic_comparison(self):
        from research.phase_iv6 import lane
        self.assertGreater(lane.audit()['fm'],0)
