import json
from unittest import TestCase
from research.phase_iii import setup_ready as sr


class SetupReady(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full,cls.selected = [[json.loads(s) for s in (sr.ROOT/(file+'.jsonl')).read_text().splitlines()]
                                 for file in ('setup-ready','setup-isolated')]

    def test_different_causes(self):
        z = sr.review(self.full,self.selected)
        self.assertEqual(z['all']['0']['hole'],2)
        for level in ('0','1'):
            for key in sr.FAULTS:
                self.assertEqual(z['all'][level][key],24)
                self.assertEqual(z['isolated'][level][key],2)
            self.assertNotIn('hole',z['isolated'][level])

    def test_early_error_is_not_a_data_failure(self):
        it = sr.jobs()
        for j,r in zip(it,self.full):
            if r['control'] and r['name']=='read_0' and r['mode']==0:
                break
        with self.assertRaises(ValueError):
            sr.classify(j,dict(r,status='compile_error'),False)
        with self.assertRaises(ValueError):
            sr.classify(j,dict(r,actual='z',check='response'),False)
        with self.assertRaises(ValueError):
            sr.classify(j,dict(r,vectors='not the same case'),False)

    def test_hole_must_be_replayed(self):
        with self.assertRaises(ValueError):
            sr.review(self.full,self.selected[:-1])
