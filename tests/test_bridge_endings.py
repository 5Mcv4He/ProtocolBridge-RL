from copy import deepcopy
import unittest

from task_families.bridge_sites_v2 import task
from task_families.bridge_sites_v1 import campaign, pins


class Endings(unittest.TestCase):
    def test_scope_is_bounded(self):
        for k in task.KEYS:
            for first in task.sites.choices(k):
                self.assertTrue(task.sites.accepts(k,first))
                self.assertFalse(task.sites.accepts(k,first[:-1]))
                for src in [first,first[:-1]]:
                    self.assertTrue(task.bank.accepts(k,src))
                    self.assertTrue(task.engine.accepts(k,src))
                for bad in [first[:-2],first+b'\n',first+b' ',first[:-1]+b' initial $finish;',
                            first[:-1]+b'\r\n',first[1:],first[:-1]+b'\x00']:
                    self.assertFalse(task.bank.accepts(k,bad))
                self.assertFalse(campaign.accepts(k,first[:-1]))
                self.assertFalse(pins.accepts(k,first[:-1]))

    def test_original_not_rewritten(self):
        z = task.design()
        self.assertEqual(z,task.read(task.PLAN))
        for k in task.KEYS:
            meta,files,deps,original = task.material(k)
            old,prior,_,_ = task.old.material(k)
            self.assertEqual(old['base_task_id'],meta['base_task_id'])
            self.assertNotEqual(old['task_id'],meta['task_id'])
            self.assertEqual(prior['workspace/bridge.sv'],files['workspace/bridge.sv']+'\n')
            self.assertIn('newline is optional',files['spec.md'])
            self.assertNotIn('newline is optional',prior['spec.md'])
            self.assertEqual(z['controls'][k]['submitted'],k=='002')

    def test_full_campaign(self):
        for path in task.FULL.glob('*.json'):
            k = path.stem
            r = task.read(path)
            task.positive(k,r)
            for name,new in [('cases',1),('source','stale'),('cross',0)]:
                invalid = deepcopy(r)
                invalid['job']['campaign'][name] = new
                with self.assertRaises(ValueError):
                    task.positive(k,invalid)
        for path in task.SDK.glob('*.json'):
            meta,_,_,_ = task.material(path.stem)
            task.worker.validate(path.stem,meta,task.read(path))
