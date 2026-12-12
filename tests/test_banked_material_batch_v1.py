import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from environment import material_batch_banked_v1 as m
from tests import test_material_admission_batch_v1 as fixtures


class BankedBatch(unittest.TestCase):
    def fixture(self,root):
        p=fixtures.AdmissionBatch().fixture(root)
        method=root/'method.json';m.save(method,{'qualified':True})
        for row in p['instances']:
            reg=row['domain']=='apb_register_v2'
            row.update(method=str(method) if reg else None,method_sha256=m.sha(method) if reg else None)
        p.update(schema='banked-crossdomain-admission-plan-v1',sources={n:m.sha(m.ROOT/n) for n in m.SOURCES},groups=m.groups(p['instances']))
        return p

    def test_stable_grouping_obeys_control_count_and_scope(self):
        def r(n=12,scope='a'):
            return dict(domain='apb_register_v2',n=n,config_sha256=scope,runtime_sha256='r',method_sha256='m')
        rows=[r(),r(),r(),r(),r(13),r(13),r(13),r(13),r(scope='other'),dict(domain='ahb_to_apb_v1')]
        with patch.object(m,'control_count',side_effect=lambda x:x['n']):
            self.assertEqual(m.groups(rows),[[0,1,2,3],[9],[4,5,6],[7],[8]])
            with self.assertRaises(ValueError):m.groups([r(49)])
        with self.assertRaises(ValueError):m.groups([dict(domain='os')])

    def test_complete_binding_and_no_manual_group_reassignment(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(m.register,'method_check'),patch.object(m.register,'runtime_check'),patch.object(m.old.ahb,'runtime_check'):
            p=self.fixture(Path(temp));self.assertEqual(m.validate(p),p)
            for change in ('source','method','groups','budget','duplicate'):
                q=copy.deepcopy(p)
                if change=='source':q['sources'].pop(next(iter(q['sources'])))
                if change=='method':q['instances'][0]['method_sha256']='0'*64
                if change=='groups':q['groups'].reverse()
                if change=='budget':q['limits']['model_calls']=1
                if change=='duplicate':q['instances'].append(q['instances'][0]);q['limits']['max_instances']=3
                with self.assertRaises(ValueError,msg=change):m.validate(q)

    def test_ahb_delegation_has_original_complete_schema(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(m.old.ahb,'runtime_check'):
            p=self.fixture(Path(temp));child=m.child_plan(p['instances'][1]);m.old.validate(child)
            self.assertEqual(child['instances'][0]['manifest_sha256'],p['instances'][1]['manifest_sha256'])
            self.assertNotIn('method',child['instances'][0])
            self.assertEqual(child['limits']['model_calls'],0)

    def test_timeout_collects_same_handle_and_does_not_replace(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(m.register,'method_check'),patch.object(m.register,'runtime_check'),patch.object(m.old.ahb,'runtime_check'):
            root=Path(temp);p=self.fixture(root);pf=root/'plan.json';m.save(pf,p)
            d=root/'runs/group-00/job';d.mkdir(parents=True);m.save(d/'deployment.json',dict(handle='existing'))
            with patch.object(m.bank_job,'launch') as launch,patch.object(m.bank_job,'recover',side_effect=TimeoutError('still observing')) as recover:
                with self.assertRaises(TimeoutError):m.run(pf,root/'runs')
                launch.assert_not_called();recover.assert_called_once()
            self.assertFalse((d.parent/'receipt.json').exists())
            self.assertEqual(len(list(d.parent.glob('observation-*.json'))),1)

    def test_partial_unlaunched_material_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(m.register,'method_check'),patch.object(m.register,'runtime_check'),patch.object(m.old.ahb,'runtime_check'):
            root=Path(temp);p=self.fixture(root);pf=root/'plan.json';m.save(pf,p)
            d=root/'runs/group-00/job';d.mkdir(parents=True);(d/'partial').write_text('keep')
            with patch.object(m.bank_job,'launch') as launch:
                with self.assertRaises(ValueError):m.run(pf,root/'runs')
                launch.assert_not_called()
            self.assertEqual((d/'partial').read_text(),'keep')


if __name__=='__main__':unittest.main()
