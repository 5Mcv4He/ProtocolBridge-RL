from collections import Counter
import unittest

from research.phase_ii.audit import fingerprint
from research.phase_v import repeat_yield as study


class PublicChoice(unittest.TestCase):
    def test_restored_bytes_and_undelivered_feedback(self):
        test = dict(action=dict(tool='test'), executed=True, observation_delivered=True,
                    observation=dict(status='PASS'))
        doc = dict(audit=dict(submitted=True), slot=dict(initial=fingerprint('a')),
                   submission='b', trace=[test, dict(executed=True, action=dict(tool='edit', content='b'))])
        self.assertFalse(study.visible_pass(doc))
        doc['trace'].append(dict(test, observation_delivered=False))
        self.assertFalse(study.visible_pass(doc))
        doc['trace'].append(dict(executed=True, action=dict(tool='edit', content='a')))
        doc['submission'] = 'a'
        self.assertTrue(study.visible_pass(doc))
        doc['audit']['submitted'] = False
        self.assertFalse(study.visible_pass(doc))

    def test_no_private_oracle(self):
        rows = [dict(visible=False, submitted=False, current_reward=None, tokens=3),
                dict(visible=False, submitted=True, current_reward=1, tokens=5),
                dict(visible=True, submitted=True, current_reward=0, tokens=7)]
        first = study.measure([rows], 3, True)
        self.assertEqual((first['first_success'], first['public_success'], first['any_success']), (1,0,1))
        self.assertEqual((first['first_tokens'], first['public_tokens']), (8,15))
        self.assertEqual(study.select([(False,False), (True,False), (True,False)], True), (1,3))
        self.assertEqual(study.select([(True,True), (True,True)], True), (0,1))
        self.assertEqual(study.select([(False,False)], True), (None,1))

    def test_nulls_consume_opportunities(self):
        rows = [dict(submitted=i<2, visible=False, current_reward=r, tokens=1)
                for i,r in enumerate([1,0,None,None,None])]
        for k in range(1,6):
            r = study.measure([rows], k, False)
            self.assertEqual(5*r['any_success'], k*r['orders'])
            self.assertEqual(r['public_success'],r['first_success'])
            self.assertEqual(r['public_starts'], k*r['orders'])
        with self.assertRaises(ValueError):
            study.measure([rows], 6, True)

    def test_archived_public_evidence(self):
        # Count positive visible tests independently of the joint ledger.
        counts = Counter()
        for doc in study.replay.documents():
            counts[study.visible_pass(doc)] += 1
        self.assertEqual(counts, {True:294, False:316})
