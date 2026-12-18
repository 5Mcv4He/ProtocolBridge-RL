import unittest

from research.phase_ii.audit import behavior, timeline
from research.phase_ii.report import STUDY, REGISTRY, ck, load, summary


class SealedAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.meta = load()
        cls.stats = summary(cls.rows)

    def test_population(self):
        self.assertEqual((len(self.rows), self.meta['receipts']), (888,6751))
        self.assertEqual(self.meta['archive']['records'],1339)
        self.assertEqual(self.meta['archive']['reviewed'],1277)
        self.assertEqual(self.meta['linkage']['components']['keep_together'],
                         dict(components=21, largest=582))
        self.assertEqual(sum(r['review_condition'] for r in self.rows),6)
        self.assertEqual(self.stats['distinct_success_files'],437)

    def test_observations(self):
        for k,n in dict(submitted=835, submitted_untested=280, untested_exhausted=269,
                        exhaustion_seen_before_untested_change=269, denied_tests=3,
                        same_byte_binary=549, repair_opportunity_chain=100,
                        regression_observed=3, first_invalid=111, success=536,
                        failure=282, null=70, tests=1808, actions=7652).items():
            self.assertEqual(self.stats['all'][k],n,k)
        for r in self.rows:
            self.assertEqual(r['limits']['tests'], 2 if r['kind']=='generated' else 4)
            if r['submitted_untested'] and not r['exhausted']:
                self.assertGreater(min(r['actions_left'],r['requests_left']),0)
        expected = ck.read(STUDY/'closure-0888.json')['sensitivity']['all_bases']
        actual = self.stats['paired']['base']
        self.assertEqual(actual['complete_pair_n'],expected['binary_pairs'])
        self.assertAlmostEqual(actual['complete_pair_gap'],expected['observed_difference'])
        for x,y in zip(actual['missing_range'],expected['possible_difference']):
            self.assertAlmostEqual(x,y)

    def test_reject_altered_inputs(self):
        r = self.rows[0]
        entries,_ = ck.campaign.inventory(REGISTRY)
        entry = entries[r['condition']]
        data = ck.read(STUDY/'training'/(r['trial']+'.json'))
        with self.assertRaises(ValueError):
            timeline(data,dict(entry,public_tests=4))
        t = next(x for x in data['trace'] if x['action']['tool']=='test')
        t['observation']['remaining_test_calls'] += 1
        with self.assertRaises(ValueError):
            timeline(data,entry)
        t['observation']['remaining_test_calls'] -= 1
        t['observation_delivered'] = False
        with self.assertRaises(ValueError):
            timeline(data,entry)

    def test_same_response_is_not_feedback_driven(self):
        base = dict(delivered=True,left=1,request=1,tokens=10)
        events = [dict(base,tool='test',action=1,version='old',status='FAIL'),
                  dict(base,tool='edit',action=2,version='new'),
                  dict(base,tool='test',action=3,version='new',status='PASS'),
                  dict(base,tool='submit',action=4,version='new')]
        self.assertFalse(behavior(events,'old',True,1)['repair_opportunity_chain'])
        for i,e in enumerate(events,1):
            e['request'] = i
        self.assertTrue(behavior(events,'old',True,1)['repair_opportunity_chain'])
        with self.assertRaises(ValueError):
            behavior(events,'old',True,0)
        events[2]['delivered'] = False
        self.assertFalse(behavior(events,'old',True,1)['repair_opportunity_chain'])
