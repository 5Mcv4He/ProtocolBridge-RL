import unittest
from collections import Counter
from research.phase_iv6 import address, bridge_review as review, handoff, remainder


class Handoff(unittest.TestCase):
    def test_number_of_opportunities(self):
        rows = review.load('handoff')
        candidates = [x for x in rows if x['control']=='submission']
        self.assertEqual(len(rows),191)
        self.assertEqual(len({x['source'] for x in candidates}),103)
        self.assertEqual(len({x['task'] for x in candidates}),22)
        self.assertEqual(sum('industrial' in x for x in rows),107)
        for r in rows:
            if r['control']!='submission':
                for mode,obs in r['observations'].items():
                    handoff.checked_control(r['control'],mode,obs)
        self.assertEqual(Counter(r['original'] for r in remainder.selected(rows)),{0:4,1:8})
        self.assertEqual(sum(x['industrial']['gap']['exit']==124 for x in candidates),1)
        self.assertEqual(sum(x['observations']['gap']['status']=='compile_error' for x in candidates),23)

    def test_isolated_lane_probe(self):
        surviving = {r['case']:r for r in remainder.selected(review.load('handoff'))}
        rows = review.load('lanes')
        self.assertEqual(len(rows),50)
        for k,x in surviving.items():
            pair = [r for r in rows if r['case']==k]
            self.assertEqual([r['unknown'] for r in pair],[0,1])
            self.assertEqual({r['source'] for r in pair},{x['source']})
            self.assertEqual(pair[0]['observation']['status'],'pass')
            self.assertEqual(pair[1]['observation']['status']=='pass',x['original']==1)

    def test_address_explanations(self):
        # At base zero an absolute address does not distinguish the two implementations.
        c = dict(base=0,size=16)
        self.assertEqual(address.patterns(c,['00000000']*2+['0000000c']*2),['local','absolute'])
        self.assertEqual(address.patterns(c,['xxxxxxxx']*4),['unresolved'])
        self.assertEqual(address.patterns(dict(base=4,size=16),['00000004','00000010']*2),
                         ['idle_absolute'])
        rows = review.load('setup')
        self.assertEqual(len(rows),41)
        self.assertEqual(Counter(tuple(r['patterns']) for r in rows if '-' in r['case']),
                         {('absolute',):36,('other',):1})
        with self.assertRaises(ValueError):
            address.parse('OBS 0 00000000\nCOMPLETE 4\n')
