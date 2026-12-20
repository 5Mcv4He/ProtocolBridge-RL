import copy
import unittest
from collections import Counter

from research.phase_iv6 import calibration as study, interruption, stability
from research.phase_iv6.coverage import read


class Calibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = []
        cls.cuts = []
        for item in read(study.DATA/'index.jsonl'):
            folder = study.DATA/item['batch']
            cls.rows.extend(read(folder/'results.jsonl'))
            cls.cuts.extend(x for x in read(folder/'sessions.jsonl') if x['schema']=='storage-stop-1')

    def test_accounting(self):
        actual = stability.rates(self.rows)
        self.assertEqual(Counter(r['reward'] for r in self.rows),{1:93,0:98,None:15})
        self.assertEqual([actual[k] for k in ('records','reviewed','submitted','binary',
                         'submitted_null','unsubmitted','first_tested','repair','requests','tokens')],
                         [206,202,192,191,1,14,202,25,1872,7494929])
        reviewed = next(r for r in self.rows if r['source']==study.restart.SUBMISSION)
        self.assertTrue(reviewed['final_public_pass'])
        self.assertEqual(reviewed['reward'],0)
        self.assertFalse(reviewed['candidate'] or reviewed['repair'])

    def test_vcs_enrollment(self):
        x = study.cross_check(study.DATA,None,False)
        self.assertEqual((x['selection_frame'],x['submissions'],x['successful_deliveries']),(106,23,11))

    def test_storage_replay(self):
        seen = set()
        self.assertEqual(len(self.cuts),4)
        for d in self.cuts:
            self.assertIsNone(interruption.replay(d,seen)['reward'])
            for change in ['repeat','promotion','response']:
                alt = copy.deepcopy(d)
                if change=='promotion':
                    alt['audit']['reward'] = 1
                if change=='response':
                    alt['calls'][0]['request'] = '0'*64
                with self.assertRaises(ValueError):
                    interruption.replay(alt,seen.copy() if change=='repeat' else set())
        self.assertEqual(len(seen),10)

    def test_pass_at_k(self):
        one = self.rows[0]
        sample = [dict(one,trial=str(i),reward=r) for i,r in enumerate([0,None,1])]
        values = stability.repeats(sample)['pass_at']
        self.assertEqual(set(values),{1,2,3})
        self.assertAlmostEqual(values[1]['mean'],1/3)
        self.assertAlmostEqual(values[2]['mean'],2/3)
        self.assertEqual(values[3]['mean'],1)
        with self.assertRaises(ValueError):
            stability.repeats(sample+[sample[0]])
        with self.assertRaises(ValueError):
            stability.repeats(sample+[dict(one,trial='four',model='other')])
