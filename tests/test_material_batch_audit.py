import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import audit_material_batch_v1 as m


class BatchCostAudit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.d = self.root / 'instance-00'; self.d.mkdir()
        plan = dict(instances=[dict(domain='apb_register_v2', manifest_sha256='manifest', config='config')])
        m.save(self.root / 'plan.json', plan)
        m.save(self.d / 'job.json', dict(status='finished', exit_code=0, started=10, ended=20))
        m.save(self.d / 'admission.json', dict(task_id='qualified'))
        (self.d / 'evidence.tgz').write_bytes(b'unit-fixture-not-industrial-evidence')
        self.cost = dict(compile_count=3, simulation_count=3, compile_seconds=7, simulation_seconds=2)
        identity = dict(role='material_instance_admission', plan_sha256=m.sha(self.root / 'plan.json'),
                        index=0, domain='apb_register_v2', manifest_sha256='manifest')
        self.record = dict(identity=identity, task_id='qualified', domain='apb_register_v2',
                           execution_seconds=10, evidence_sha256=m.sha(self.d / 'evidence.tgz'),
                           model_calls=0, status='admitted', admission_sha256=m.sha(self.d / 'admission.json'), cost=self.cost)
        m.save(self.d / 'receipt.json', self.record)
        self.summary = dict(schema='material-admission-batch-results-v1', requested=1, records=[self.record],
                            admitted=1, complete=True, execution_seconds=10, model_calls=0)
        m.save(self.root / 'result.json', self.summary); m.save(self.root / 'progress.json', [self.record])
        self.enterContext(patch.object(m, 'validate', side_effect=lambda x: x))
        self.enterContext(patch.object(m, 'deployment', return_value=({}, 'module', [], [], '.')))
        self.enterContext(patch.object(m, 'verify_request'))
        self.enterContext(patch.object(m.ADAPTERS['apb_register_v2'], 'validate', return_value=dict(task_id='qualified')))
        self.enterContext(patch.object(m, 'measured_cost', return_value=self.cost))

    def audit(self):
        return m.audit(self.root / 'plan.json', self.root)

    def test_cost_is_derived_from_execution_not_receipt(self):
        result = self.audit(); self.assertEqual(result['compile_count'], 3)
        for field in ('execution_seconds', 'cost', 'evidence_sha256'):
            r = copy.deepcopy(self.record)
            if field == 'cost': r[field]['compile_count'] = 0
            elif field == 'execution_seconds': r[field] = 0
            else: r[field] = 'changed'
            m.save(self.d / 'receipt.json', r)
            with self.assertRaises(ValueError): self.audit()

    def test_incomplete_and_false_aggregate_rejected(self):
        for changes in ({'complete': False}, {'execution_seconds': 0}, {'records': []}):
            m.save(self.root / 'result.json', dict(self.summary, **changes))
            with self.assertRaises(ValueError): self.audit()

    def test_nonterminal_job_cannot_obtain_batch_audit(self):
        for status, code in [('running', None), ('finished', 1)]:
            m.save(self.d / 'job.json', dict(status=status, exit_code=code, started=10, ended=20))
            with self.assertRaises(ValueError): self.audit()


if __name__ == '__main__':
    unittest.main()
