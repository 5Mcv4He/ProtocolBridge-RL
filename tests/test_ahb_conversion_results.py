import unittest
from task_families.ahb_to_apb_v1.campaign import classify

class ConversionResults(unittest.TestCase):
    def setUp(self):
        self.m=dict(requests=27,apb_transfers=25,errors=4,wait_edges=24,
                    rows=[dict(positive=True,fault=0),dict(positive=False,fault=1)])
        self.good='PB_A2P_RESPONSE_IDENTITY addresses=2\nPB_CONTROL selected=0\nPB_A2P_OVERLAP observed=0 requested=0\nPB_A2P_DONE accepted=27 completed=27 apb=25 monitor=25 errors=4 waits=24\nUVM_ERROR : 0\nUVM_FATAL : 0\n'

    def test_positive_counts_and_selector(self):
        self.assertTrue(classify(self.good,0,self.m,0)['expected'])
        for bad in [self.good.replace('addresses=2','addresses=1'), self.good.replace('completed=27','completed=26'),self.good.replace('monitor=25','monitor=0'),self.good.replace('selected=0','selected=1'),self.good.replace('waits=24','waits=23'),self.good+'PB_CONTROL selected=0\n']:
            self.assertFalse(classify(bad,0,self.m,0)['expected'])
        self.assertFalse(classify(self.good,124,self.m,0)['expected'])

    def test_runtime_negative_is_not_compile_failure(self):
        bad='PB_CONTROL selected=1\nUVM_ERROR x [PB_FUNCTION] mismatch\nUVM_ERROR : 1\nUVM_FATAL : 0\n'
        self.assertTrue(classify(bad,0,self.m,1)['expected'])
        self.assertFalse(classify(bad,1,self.m,1)['expected'])
        self.assertFalse(classify(bad+'PB_INFRA',0,self.m,1)['expected'])
        self.assertFalse(classify(bad.replace('PB_FUNCTION','unknown'),0,self.m,1)['expected'])
        self.assertFalse(classify(self.good.replace('selected=0','selected=1'),0,self.m,1)['expected'])

    def test_response_control_and_environment_fault_are_distinct(self):
        self.m['rows'].append(dict(positive=False,fault=10))
        log='PB_CONTROL selected=2\nUVM_ERROR x [PB_TIMING] unexpected error\nUVM_ERROR : 1\nUVM_FATAL : 0\n'
        self.assertEqual(classify(log,0,self.m,2)['status'],'RTL_FAIL')
        self.assertTrue(classify(log,0,self.m,2)['expected'])
        broken=log+'UVM_FATAL x [PB_INFRA] actual response differs\n'
        self.assertEqual(classify(broken,0,self.m,2),dict(status='ENV_ERROR',expected=False))
        self.assertFalse(classify(self.good+'PB_A2P_RESPONSE_IDENTITY addresses=2\n',0,self.m,0)['expected'])
        self.assertFalse(classify(self.good.replace('PB_A2P_RESPONSE_IDENTITY addresses=2\n',''),0,self.m,0)['expected'])

    def test_reset_after_external_commit_requires_preserved_read_and_no_retirement(self):
        log=self.good.replace('accepted=27 completed=27 apb=25 monitor=25','accepted=26 completed=26 apb=24 monitor=24')
        log+='PB_A2P_RESET cancelled=1 stage=3\nPB_A2P_COMMIT_RESET external=1 retired=0 preserved_reads=1\n'
        self.assertTrue(classify(log,0,self.m,0,3)['expected'])
        for bad in (log.replace('preserved_reads=1','preserved_reads=0'),log.replace('retired=0','retired=1'),log.replace('external=1','external=0'),self.good+'PB_A2P_RESET cancelled=1 stage=3\n'):
            self.assertFalse(classify(bad,0,self.m,0,3)['expected'])
