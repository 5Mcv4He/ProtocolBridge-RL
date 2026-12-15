import json
import unittest

from research.activity_lineage_v4 import HOME, report, read, fingerprint


class ContinuationReview(unittest.TestCase):
    def test_rebuild_and_separate(self):
        stored = read(HOME.parent/'activity-v4/lineage.json')
        self.assertEqual(json.loads(json.dumps(report())),stored)
        by_id = {r['trial']:r for r in stored['rows']}
        self.assertEqual(len(by_id),84)
        self.assertEqual(len(stored['matching_start_and_final']),16)
        for child,parents in stored['matching_start_and_final'].items():
            for parent in parents:
                self.assertEqual(by_id[parent]['block'],by_id[child]['block'])
                self.assertEqual(by_id[parent]['final'],by_id[child]['start'])
        short = stored['review_views']['fewest_tokens']
        repairs = stored['review_views']['retested_first']
        self.assertEqual(len(short['strict_repairs']),4)
        self.assertEqual(len(repairs['strict_repairs']),6)
        picked = [by_id[e] for e in repairs['trials']]
        self.assertEqual({by_id[x]['final'] for x in short['trials']},{r['final'] for r in picked})
        self.assertEqual(len(picked),len({r['final'] for r in picked}))
        self.assertTrue(all(r['manifest'] and r['reward']==1 for r in picked))
        private = by_id['av3-e-00']
        self.assertEqual(private['uses'],['excluded'])
        self.assertEqual(private['reward'],0)
        self.assertNotIn('retested_repair',by_id['av4-o-03']['uses'])

    def test_normalization_boundaries(self):
        self.assertIsNone(fingerprint(b'[]'))
        self.assertIsNone(fingerprint(b'[[true,1]]'))
        self.assertEqual(fingerprint(b'[[1,2]]'),fingerprint(b'[[1, 2]]'))
        self.assertNotEqual(fingerprint(b'[[1,2]]'),fingerprint(b'[[2,1]]'))
