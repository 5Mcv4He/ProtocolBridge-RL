import copy
import hashlib
import unittest
from environment.material_domains_v2 import load
from environment.native_tools.run_material_v2 import execution_mode,required_sources,unchanged,ROOT,sha
from environment.native_tools.mechanism_audit_v1 import audit


class MaterialConsumer(unittest.TestCase):
    def test_domain_not_task_id_or_arbitrary_module(self):
        for domain in ('apb_register_v2',):
            self.assertTrue(callable(load(domain).Backend))
            sources=required_sources(domain)
            plan=dict(domain=domain,source_files={n:sha(ROOT/n) for n in sources})
            self.assertTrue(unchanged(plan))
            plan['source_files'].pop(next(iter(sources)));self.assertFalse(unchanged(plan))
        for domain in ('a2p_byte_offset_v1','os','environment.ahb_backend_v1',None):
            with self.assertRaises(ValueError):load(domain)

    def test_scripted_actions_never_enter_model_condition(self):
        call=dict(type='tool-call',id='1',name='read',arguments='{}')
        self.assertEqual(execution_mode(dict(mode='model',trials=[{}])),'model')
        self.assertEqual(execution_mode(dict(mode='mechanism',trials=[dict(mechanism_calls=[call])])),'mechanism')
        for plan in (dict(mode='model',trials=[dict(mechanism_calls=[call])]),
                     dict(mode='mechanism',trials=[{}]),
                     dict(mode='mechanism',trials=[dict(mechanism_calls=[call,call])]),
                     dict(mode=None,trials=[])):
            with self.assertRaises(ValueError):execution_mode(plan)

    def test_actual_sdk_result_identity_is_required_without_model_exposure_claim(self):
        text='{"status":"SUBMITTED"}'
        planned=[dict(type='tool-call',id='1',name='submit',arguments='{}')]
        calls=[dict(request=dict(call_id='1',name='submit'),raw_arguments='{}',
                    observation_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                    observation=dict(status='SUBMITTED'),executed=True,model_receipt_confirmed=False)]
        events=[dict(kind='mechanism_result',result=dict(concluded=True,results=[
            dict(callId='1',result=dict(isError=False,content=[dict(type='text',text=text)]))]))]
        result=audit(events,calls,[],planned,True)
        self.assertEqual(result['observations_exposed_to_model'],0)
        changed=copy.deepcopy(events);changed[0]['result']['results'][0]['result']['content'][0]['text']='different'
        with self.assertRaises(ValueError):audit(changed,calls,[],planned,True)
        with self.assertRaises(ValueError):audit(events,calls,[{}],planned,True)

    def test_preflight_failure_is_saved_and_existing_episode_never_restarted(self):
        import json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from environment.native_tools.run_material_v2 import execute
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'episode'
            with patch('environment.native_tools.run_material_v2.run',side_effect=ValueError('secret detail')) as run:
                result=execute('missing.json','t1',out)
                self.assertIsNone(result['terminal']['reward'])
                self.assertEqual(result['phase'],'preflight')
                self.assertNotIn('secret detail',(out/'result.json').read_text())
                with self.assertRaises(ValueError):execute('missing.json','t1',out)
                self.assertEqual(run.call_count,1)

    def test_version_has_no_hidden_prompt_or_budget_change(self):
        from environment.native_tools.run_material_v2 import prompt
        from environment.native_tools.run_material_v1 import prompt as old
        self.assertEqual(prompt('bridge.sv'),old('bridge.sv'))
        text=(ROOT/'environment/native_tools/run_material_v1.py').read_text()
        for old,new in [('material_domains_v1','material_domains_v2'),('run_material_v1','run_material_v2'),
                        ('native-engineering-material-rollout-v1','native-engineering-material-rollout-v2'),
                        ('native-engineering-material-study-v1','native-engineering-material-study-v2')]:
            text=text.replace(old,new)
        self.assertEqual(text,(ROOT/'environment/native_tools/run_material_v2.py').read_text())

    def test_old_domain_and_old_receipt_are_not_new_qualification(self):
        import json,tempfile
        from pathlib import Path
        from environment.register_admission_v2 import runtime_check
        with self.assertRaises(ValueError):load('apb_register_v1')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'old.json';p.write_text(json.dumps(dict(schema='register-runtime-qualification-v1',qualified=True)))
            with self.assertRaises(ValueError):runtime_check(p,'unused')

    def test_exact_native_dependency_set(self):
        from environment.register_admission_v2 import source_match,NATIVE_FILES
        rows={n:sha(ROOT/n) for n in NATIVE_FILES}
        self.assertEqual(source_match(rows,NATIVE_FILES),rows)
        for changed in ({k:v for k,v in rows.items() if k!=NATIVE_FILES[0]},dict(rows,extra='0'*64)):
            with self.assertRaises(ValueError):source_match(changed,NATIVE_FILES)
