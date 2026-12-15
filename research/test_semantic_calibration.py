"""Public byte and receipt checks. No inference or private vectors needed."""
import unittest
from task_families.register_faults_v1 import FAULTS, ORIGINAL, ROOT, produce, read, sha


class AccessConditions(unittest.TestCase):
    def setUp(self):
        src = ROOT/'experiments/rollout-calibration-v2/mixed/exchange/rc2-p3-00/artifacts'
        self.valid = (src/(ORIGINAL+'.sv')).read_bytes()

    def test_unqualified(self):
        with self.assertRaises(ValueError):
            produce(self.valid + b' ', 'clear')
        with self.assertRaises(ValueError):
            produce(self.valid, 'renamed')

    def test_interactions(self):
        rw = produce(self.valid,'replace')
        lanes = produce(self.valid,'lanes')
        both = produce(self.valid,'joint')
        self.assertIn(b'reg_rw & ~(pwdata & rw_enable)',both)
        self.assertNotIn(b'reg_rw & ~(pwdata & rw_enable)',lanes)
        self.assertEqual(lanes.split(b'w1c_enable =')[0],both.split(b'w1c_enable =')[0])
        self.assertEqual(rw.split(b'w1c_enable =')[1],both.split(b'w1c_enable =')[1])
        self.assertEqual(len({produce(self.valid,k) for k in FAULTS}),4)

    def test_witness_roles(self):
        for key in FAULTS:
            folder = ROOT/'tasks'/('sc1_'+key+'_v1')
            meta = read(folder/'task.json')
            src = folder/'workspace/bridge.sv'
            self.assertEqual(src.read_bytes(),produce(self.valid,key))
            for name, controls in meta['controls'].items():
                self.assertEqual(set(controls),{'public','terminal'})
                self.assertEqual(len({r['frozen_input_sha256'] for r in controls.values()}),2)
                for r in controls.values():
                    self.assertEqual((r['compile_exit'],r['simulation_exit']), (0,0))
                    if name=='positive':
                        self.assertEqual(r['source_sha256'], ORIGINAL)
                        self.assertGreater(r['checked'],0)
                    else:
                        self.assertEqual(r['source_sha256'],sha(src))
                        self.assertEqual(r['category'],'transaction_functional_error')
