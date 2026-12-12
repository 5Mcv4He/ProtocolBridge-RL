import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from research.material_distribution_v1 import features,select

class Distribution(unittest.TestCase):
    def setUp(self):
        self.a=json.loads(Path('experiments/task-space-v2/crossdomain-admission-round1/results.json').read_text())
        self.p=json.loads(Path('experiments/task-space-v2/crossdomain-material-round1/production-plan.json').read_text())
        self.b=[json.loads(Path('experiments/task-space-v2/crossdomain-calibration-r1/behavior-%d.json'%i).read_text()) for i in range(3)]
    def test_excludes_admitted_and_ignores_heldout_fields(self):
        r=select(self.p,self.a,self.b,4,1500)
        old={x['task_id'] for x in self.a['records']}
        self.assertTrue(r['complete']);self.assertFalse(old&{x['task_id'] for x in r['selected']})
        b=copy.deepcopy(self.b)
        for x in b:x['heldout_reward']='UNREAD';x['reserved_evaluation']={'sensitive':'UNREAD'}
        self.assertEqual(r,select(self.p,self.a,b,4,1500))
    def test_budget_and_duplicate_evidence(self):
        self.assertFalse(select(self.p,self.a,self.b,4,1)['complete'])
        with self.assertRaises(ValueError):select(self.p,self.a,self.b+self.b[:1],4,1500)
        a=copy.deepcopy(self.a);a['records'][0]['status']='static_only'
        with self.assertRaises(ValueError):select(self.p,a,self.b,4,1500)
    def test_feature_interaction_is_derived_not_declared(self):
        c={'task_id':'a2p_feature_probe_v1','base':0xffffffd0,'size':48,'transfer_bytes':[1,2,4],'delivery':'rtl_implementation'}
        f=features('ahb_to_apb_v1',c)
        self.assertIn('exact_top&nonpower_window',f);self.assertIn('nonpower_window&subword',f)
        c['size']=64
        with self.assertRaises(ValueError):features('ahb_to_apb_v1',c)
