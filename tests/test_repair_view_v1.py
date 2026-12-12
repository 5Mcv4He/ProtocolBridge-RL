"""Repair identity and qualification guards; real SDK/EDA is separate evidence."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from environment import repair_view_v1 as view
from environment import repair_consumer_v1 as consumer
from environment.native_tools import run_repair_v1 as runner


class RepairView(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'manifest.json').write_text('{}')
        self.meta=dict(domain='apb_register_v2',base_task_id='base',repair_id='repair_alias_v1',initial_sha256='a'*64)
        self.enterContext(patch.object(view.materials,'validate',return_value=self.meta))
        self.binding=dict(starter=str(self.root),manifest_sha256=view.sha(self.root/'manifest.json'),repair_id='repair_alias_v1',initial_sha256='a'*64)

    def test_exact_contract_and_start_are_bound(self):
        self.assertEqual(view.resolve(self.binding,'apb_register_v2','admission','config','base')[1],self.meta)
        for changes in ({'initial_sha256':'b'*64},{'repair_id':'other'},{'verifier':'override'}, {'manifest_sha256':'c'*64}):
            with self.assertRaises(ValueError):view.resolve(dict(self.binding,**changes),'apb_register_v2','admission','config','base')
        with self.assertRaises(ValueError):view.resolve(self.binding,'apb_register_v2','admission','config','other')

    def test_other_domain_cannot_inherit_qualification(self):
        with self.assertRaises(ValueError):view.resolve(self.binding,'ahb_to_apb_v1','admission','config','base')
        with patch.object(view.materials,'validate',side_effect=ValueError('stale functional witness')):
            with self.assertRaises(ValueError):view.resolve(self.binding,'apb_register_v2','admission','config','base')

    def test_preparation_without_receipt_cannot_enable_model(self):
        plan=dict(domain='apb_register_v2',config='config',mode='model',trials=[dict(admission='admission')])
        with patch.object(consumer,'base_prepare',return_value=plan),patch.object(consumer,'bind',return_value=self.binding),patch.object(runner,'required_sources',return_value=[]):
            r=consumer.prepare('pool','base','inputs',self.root,None,self.root/'plan.json','trial')
        self.assertEqual(r['mode'],'mechanism')
        self.assertNotIn('repair_qualification',r)
        with self.assertRaises(ValueError):runner.execution_mode(r) # no scripted calls, no silent execution
        with self.assertRaises(ValueError):consumer.prepare('pool','base','inputs',self.root,None,self.root/'plan.json','trial')

    def test_bad_qualification_rejected_before_plan_creation(self):
        plan=dict(domain='apb_register_v2',config='config',trials=[dict(admission='admission')])
        with patch.object(consumer,'base_prepare',return_value=plan),patch.object(consumer,'bind',return_value=self.binding),patch('environment.repair_consumer_qualification_v1.validate',side_effect=ValueError('unqualified')):
            with self.assertRaises(ValueError):consumer.prepare('pool','base','inputs',self.root,'receipt',self.root/'plan.json','trial')
        self.assertFalse((self.root/'plan.json').exists())

    def test_model_cannot_contain_scripted_reference_edit(self):
        with self.assertRaises(ValueError):runner.execution_mode(dict(mode='model',trials=[dict(mechanism_calls=[])]))


if __name__=='__main__':unittest.main()
