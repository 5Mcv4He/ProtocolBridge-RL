import unittest
from task_families.response_slots import design as d,score


class Ownership(unittest.TestCase):
    def test_backpressure_and_same_edge_reuse(self):
        for timing in ('elastic','registered'):
            obj = d.Endpoint(d.READ,timing+'_zero',False)
            rows = list(score.predict(obj,score.drivers(obj,1,0)))
            self.assertEqual(rows[3][1:4],(1,1,14))
            self.assertEqual(rows[5],(0,0,0,0,1,0,1))
            self.assertEqual(rows[6][0],int(timing=='elastic'))
            self.assertEqual(rows[7][1:4],(1,0,38))

    def test_tags_live_through_first_beat(self):
        for policy in ('abort','drain'):
            obj = d.Endpoint(d.BURST,'elastic_'+policy,False)
            rows = list(score.predict(obj,score.drivers(obj,1,0)))
            self.assertEqual(rows[3],(0,0,0,254,3))
            self.assertEqual(rows[4][2:4],(int(policy=='abort'),38))
            self.assertEqual(rows[5][:4],(1,0,1,2))
            self.assertEqual(rows[6][1],int(policy=='abort'))
            self.assertEqual(rows[7][3],99)

    def test_behavioral_separation(self):
        for family in (d.READ,d.BURST):
            for seed,n in score.STAGES.values():
                objects = [d.Endpoint(family,m,False) for m in d.modes(family)]
                seq = list(score.drivers(objects[0],seed,n))
                self.assertEqual(len({tuple(score.predict(q,seq)) for q in objects}),4)
