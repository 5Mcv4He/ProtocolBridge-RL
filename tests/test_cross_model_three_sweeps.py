import unittest

from research.cross_model_three_sweeps import SERVICES, classify


class ThreeSweepsTests(unittest.TestCase):
    def setUp(self):
        self.slots = [dict(task='test',base='base',family='group',condition='condition',
                           trial=f'{i}-{p}',repeat=i,provider=p)
                      for i in (1,2,3) for p in SERVICES]
        self.rows = {s['trial']:dict(s,reviewed=True,submitted=True,reward=1) for s in self.slots}

    def test_reversal_is_counted_once(self):
        self.assertEqual(classify(self.slots,self.rows,[])['counts'],{'both_pass':1})
        self.rows['1-deepseek']['reward'] = 0
        self.rows['3-qwen']['reward'] = 0
        data = classify(self.slots,self.rows,[])
        self.assertEqual(data['counts'],dict(variable=1,deepseek_changed=1,qwen_changed=1,
                                              direction_changed=1))
        self.assertEqual(data['by_base']['base'],data['counts'])

    def test_hold_and_null_do_not_enter_full_comparison(self):
        self.rows['3-qwen']['reward'] = None
        self.assertEqual(classify(self.slots,self.rows,[])['counts'],{'unresolved':1})
        self.assertEqual(classify(self.slots,self.rows,['3-qwen'])['counts'],{'review':1})
        del self.rows['3-qwen']
        self.assertEqual(classify(self.slots,self.rows,[])['counts'],{'incomplete':1})
        with self.assertRaises(ValueError):
            classify(self.slots,self.rows,['3-qwen'])

    def test_drift_rejected(self):
        self.slots[-1]['base'] = 'replacement'
        with self.assertRaises(ValueError):
            classify(self.slots,self.rows,[])
