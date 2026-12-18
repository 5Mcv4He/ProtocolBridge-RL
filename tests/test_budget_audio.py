from unittest import TestCase
from research.phase_iv import budget as b, preserve


class Budget(TestCase):
    def test_arm_identity(self):
        for suite,count in [('stereo-budget',120),('scan-budget',112)]:
            ids = list(b.order(suite))
            self.assertEqual(len({s['trial'] for s in ids}),count)
            self.assertEqual(sum(i['arm']=='T2' for i in ids[::2]),count//4)
            for l,r in zip(ids[::2],ids[1::2]):
                self.assertEqual(l['condition'],r['condition'])
                self.assertNotEqual(l['limits']['tests'],r['limits']['tests'])

    def test_replay(self):
        attempts = list(b.records('stereo-budget'))
        self.assertEqual(len(attempts),120)
        rows = [r for r,d in attempts]
        panel = b.panel(rows)
        self.assertEqual((panel['requests'],panel['repair'],panel['submitted']),(857,14,118))
        results = preserve.census([preserve.review(d) for r,d in attempts])
        self.assertEqual((results['fixed'],results['broke_other'],results['complete']),(38,15,17))
        with self.assertRaises(ValueError):
            b.compare(rows[1:])
        doc = attempts[0][1]
        doc['calls'][0]['request'] = 'a'*64
        with self.assertRaises(ValueError):
            b.exchange.replay(doc)
