import tempfile
import unittest
from pathlib import Path
from task_families.apb_register_v2.generate import generate
from task_families.apb_register_bank_v2.materialize import materialize


class CorrectedBank(unittest.TestCase):
    def contract(self,name,wait):
        return dict(task_id='apb_register_'+name+'_v1',wait_cycles=wait,registers=[
            dict(address=4,reset=1,write_mask=0xffffffff,access='rw'),
            dict(address=20,reset=2,write_mask=0xffffffff,access='w1c')])

    def test_all_controls_and_reset_checker_are_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);generate(self.contract('first',0),p/'a');generate(self.contract('second',3),p/'b')
            m=materialize([p/'a',p/'b'],p/'bank')
            original=Path('task_families/apb_register_v2/tb.sv.in').read_text()
            self.assertEqual((p/'bank/tb.sv').read_text(),original.replace('[REG_COUNT]','[4]'))
            self.assertIn('PB_REGISTER_RESET_SAMPLES',(p/'bank/tb.sv').read_text())
            self.assertEqual(sum(x['positive'] for x in m['rows']),6)
            for x in m['rows']:
                package=p/('a' if 'first' in x['task_id'] else 'b')
                self.assertEqual((p/'bank/sources'/('%d.sv'%x['index'])).read_bytes(),(package/x['source']).read_bytes())
            self.assertEqual(len([x for x in m['rows'] if x['source']=='fixtures/bad_ready_in_reset.sv']),2)
            self.assertFalse(m['admitted'])

    def test_stale_or_duplicate_material_rejected_before_output(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);generate(self.contract('first',0),p/'a')
            with self.assertRaises(ValueError):materialize([p/'a',p/'a'],p/'bank')
            self.assertFalse((p/'bank').exists())
            (p/'a/verification/tb.sv').write_text('old checker')
            with self.assertRaises(ValueError):materialize([p/'a'],p/'bank')
            self.assertFalse((p/'bank').exists())

    def test_v1_material_cannot_be_silently_upgraded(self):
        from task_families.apb_register_v1.generate import generate as old
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);old(self.contract('old',0),p/'a')
            with self.assertRaises(ValueError):materialize([p/'a'],p/'bank')

    def test_budget_and_dependency_binding_reject_changes(self):
        import json
        from verification_components.register_build_v2.study import check,SOURCES,sha,ROOT
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);generate(self.contract('bounded',0),p/'a')
            config=p/'config.json';config.write_text('{}')
            meta=json.loads((p/'a/task.json').read_text());count=len(meta['references'])+len(meta['negative_controls'])
            value=dict(schema='register-matched-build-study-v2',sources={n:sha(ROOT/n) for n in SOURCES},
                config_sha256=sha(config),order=['shared','fresh'],model_calls=0,commercial_concurrency=1,max_seconds=1800,
                packages=[dict(path=str(p/'a'),manifest_sha256=sha(p/'a/manifest.json'))],
                max_compiles=count+1,max_simulations=2*count+3,seed=37,random_count=24,
                invalid_selection_checks=['missing','negative','past_end'])
            plan=p/'plan.json';plan.write_text(json.dumps(value));self.assertEqual(check(plan,config),value)
            for change in ({'max_compiles':1},{'max_simulations':2},{'sources':{}},{'model_calls':1},{'random_count':0},{'max_seconds':100000}):
                plan.write_text(json.dumps(dict(value,**change)))
                with self.assertRaises(ValueError):check(plan,config)

    def test_plan_preparation_is_bounded_and_exclusive(self):
        from verification_components.register_build_v2.prepare import prepare
        from verification_components.register_build_v2.study import check
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);generate(self.contract('plan',0),p/'a');(p/'config.json').write_text('{}')
            r=prepare([p/'a'],p/'config.json',p/'plan.json')
            self.assertEqual(check(p/'plan.json',p/'config.json'),r)
            with self.assertRaises(ValueError):prepare([p/'a'],p/'config.json',p/'plan.json')
            with self.assertRaises(ValueError):prepare([p/'a',p/'a'],p/'config.json',p/'invalid.json')
            self.assertFalse((p/'invalid.json').exists())


if __name__=='__main__':unittest.main()
