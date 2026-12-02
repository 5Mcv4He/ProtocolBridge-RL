import unittest
from task_families.ahb_to_apb_v1.campaign import classify

class ConversionResults(unittest.TestCase):
    def setUp(self):
        self.m=dict(requests=27,apb_transfers=25,errors=4,wait_edges=24,
                    rows=[dict(positive=True,fault=0),dict(positive=False,fault=1)])
        self.good='PB_CONTROL selected=0\nPB_A2P_OVERLAP observed=0 requested=0\nPB_A2P_DONE accepted=27 completed=27 apb=25 monitor=25 errors=4 waits=24\nUVM_ERROR : 0\nUVM_FATAL : 0\n'

    def test_positive_counts_and_selector(self):
        self.assertTrue(classify(self.good,0,self.m,0)['expected'])
        for bad in [self.good.replace('completed=27','completed=26'),self.good.replace('monitor=25','monitor=0'),self.good.replace('selected=0','selected=1'),self.good.replace('waits=24','waits=23'),self.good+'PB_CONTROL selected=0\n']:
            self.assertFalse(classify(bad,0,self.m,0)['expected'])
        self.assertFalse(classify(self.good,124,self.m,0)['expected'])

    def test_runtime_negative_is_not_compile_failure(self):
        bad='PB_CONTROL selected=1\nUVM_ERROR x [PB_FUNCTION] mismatch\nUVM_ERROR : 1\nUVM_FATAL : 0\n'
        self.assertTrue(classify(bad,0,self.m,1)['expected'])
        self.assertFalse(classify(bad,1,self.m,1)['expected'])
        self.assertFalse(classify(bad+'PB_INFRA',0,self.m,1)['expected'])
        self.assertFalse(classify(bad.replace('PB_FUNCTION','unknown'),0,self.m,1)['expected'])
        self.assertFalse(classify(self.good.replace('selected=0','selected=1'),0,self.m,1)['expected'])
