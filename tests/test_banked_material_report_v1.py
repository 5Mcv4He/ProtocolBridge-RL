import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import banked_material_report_v1 as m


class BankedReport(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.runs=self.root/'runs';self.runs.mkdir()
        self.plan=self.root/'plan.json';self.base=self.root/'base.json'
        self.index=self.root/'next.json';self.out=self.root/'public'
        self.cost=dict(compile_count=1,simulation_count=7,compile_seconds=3,simulation_seconds=4)
        self.checked=dict(cost=self.cost,execution_seconds=8,model_calls=0,new_eda_calls=0)
        self.instances=[];members=[]
        runtime=self.root/'runtime.json';m.save(runtime,dict(toolchain=dict(vcs='version',license='DO_NOT_PUBLISH')))
        for i in range(2):
            package=self.root/('package%d'%i);package.mkdir()
            m.save(package/'contract.json',dict(task_id='t%d'%i))
            a=self.root/('admission%d.json'%i)
            m.save(a,dict(task_id='t%d'%i,package=str(package),package_manifest_sha256=str(i),runtime=str(runtime),
                positive_controls=1,negative_controls=1,controls=[dict(source='reference.sv',source_sha256='h',
                input_sha256='i',positive=True,outcome={'category':'pass','raw_log':'DO_NOT_PUBLISH',
                    'activity':{'requests':3,'vector':'DO_NOT_PUBLISH'}},raw_log='DO_NOT_PUBLISH')]))
            self.instances.append(dict(domain='apb_register_v2',config='private-config',config_sha256='c',package=str(package)))
            members.append(dict(index=i,file=str(a),task_id='t%d'%i))
        m.save(self.plan,dict(instances=self.instances,sources={},groups=[[0,1]],limits={},selection_reason='All remaining candidates'))
        m.save(self.runs/'result.json',dict(groups=[dict(domain='apb_register_v2',group_index=0,
            admissions=members,archive_sha256='archive',execution_seconds=8,cost=self.cost)]))
        m.save(self.base,dict(entries=[]))
        self.old=dict(count=0,tasks=[dict(domain='apb_register_v2',config_sha256='c',runner=m.RUNNERS['apb_register_v2'],
            consumer_qualification='qualified-v3'),dict(domain='apb_register_v2',config_sha256='c',
            runner='environment.native_tools.run_material_v2',consumer_qualification='different-profile')])
        self.new=dict(count=2,source_matched_count=2,withheld=[],quality_reviews_sha256='q',tasks=[
            dict(task_id='t0',config='DO_NOT_PUBLISH'),dict(task_id='t1',config='DO_NOT_PUBLISH')])

    def report(self):return m.report(self.plan,self.runs,self.base,self.index,self.out)

    def test_group_cost_counted_once_and_profile_filtered(self):
        with patch.object(m,'audit',return_value=self.checked),patch.object(m,'query',side_effect=[self.old,self.new]):
            self.assertEqual(self.report()['admitted'],2)
        result=m.read(self.out/'results.json')
        self.assertEqual(result['cost']['compile_count'],1)
        self.assertEqual(len(result['group_costs']),1)
        self.assertTrue(all('cost' not in r for r in result['records']))
        self.assertTrue(all(r['consumer_qualification']=='qualified-v3' for r in m.read(self.index)['entries']))
        self.assertNotIn('DO_NOT_PUBLISH',''.join(p.read_text() for p in self.out.iterdir()))

    def test_failed_audit_or_pool_query_leaves_no_published_index(self):
        with patch.object(m,'audit',side_effect=ValueError('incomplete')),patch.object(m,'query') as query:
            with self.assertRaises(ValueError):self.report()
            query.assert_not_called()
        self.assertFalse(self.index.exists());self.assertFalse(self.out.exists())
        with patch.object(m,'audit',return_value=self.checked),patch.object(m,'query',side_effect=[self.old,ValueError('scope differs')]):
            with self.assertRaises(ValueError):self.report()
        self.assertFalse(self.index.exists());self.assertFalse(self.out.exists())

    def test_held_or_missing_consumer_cannot_be_counted_as_runnable(self):
        for result in (dict(self.new,count=1),):
            with patch.object(m,'audit',return_value=self.checked),patch.object(m,'query',side_effect=[self.old,result]):
                with self.assertRaises(ValueError):self.report()
        old=copy.deepcopy(self.old);old['tasks']=old['tasks'][1:]
        with patch.object(m,'audit',return_value=self.checked),patch.object(m,'query',return_value=old):
            with self.assertRaises(ValueError):self.report()
        self.assertFalse(self.index.exists());self.assertFalse(self.out.exists())

    def test_existing_publication_is_never_overwritten(self):
        self.index.write_text('preserve')
        with patch.object(m,'audit') as audit:
            with self.assertRaises(ValueError):self.report()
            audit.assert_not_called()
        self.assertEqual(self.index.read_text(),'preserve')


if __name__=='__main__':unittest.main()
