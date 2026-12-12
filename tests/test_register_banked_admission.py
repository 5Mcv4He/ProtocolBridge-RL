"""Bank controls are complete workloads, never copied task verdicts."""
import json
import tempfile
import unittest
import io
import tarfile
from pathlib import Path
from task_families.apb_register_v2.generate import generate
from verification_components.register_build_v2.bank import check
from verification_components.register_build_v2.bank_plan import prepare


class BankPlans(unittest.TestCase):
    def make(self, p):
        generate(dict(task_id='apb_register_bank_plan_v1',wait_cycles=3,registers=[
            dict(address=4,reset=1,write_mask=0xffffffff,access='rw'),
            dict(address=20,reset=2,write_mask=0xffffffff,access='w1c')]),p/'material')
        (p/'config.json').write_text('{}')
        return prepare([p/'material'],p/'config.json',p/'plan.json')

    def test_exact_complete_workload(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);value=self.make(p)
            meta=json.loads((p/'material/task.json').read_text())
            self.assertEqual(value['max_compiles'],1)
            self.assertEqual(value['max_simulations'],len(meta['references'])+len(meta['negative_controls'])+3)
            self.assertEqual(check(p/'plan.json',p/'config.json'),value)
            with self.assertRaises(ValueError):prepare([p/'material'],p/'config.json',p/'plan.json')

    def test_relative_paths_are_bound_to_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);value=self.make(p);value['packages'][0]['path']='material'
            (p/'plan.json').write_text(json.dumps(value))
            self.assertEqual(check(p/'plan.json',p/'config.json'),value)

    def test_missing_controls_or_dependency_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);value=self.make(p)
            for mutation in ({'max_compiles':0},{'max_simulations':2},{'sources':{}},
                             {'model_calls':1},{'order':['fresh']},{'random_count':0},
                             {'invalid_selection_checks':[]},{'packages':value['packages']*2}):
                (p/'plan.json').write_text(json.dumps(dict(value,**mutation)))
                with self.assertRaises(ValueError):check(p/'plan.json',p/'config.json')


class EvidenceArchive(unittest.TestCase):
    def test_actual_bytes_not_only_recorded_hash(self):
        from environment.register_banked_admission_v1 import archive_check
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);(p/'evidence').mkdir();(p/'evidence/result.json').write_bytes(b'complete')
            with tarfile.open(p/'evidence.tgz','w:gz') as t:
                f=tarfile.TarInfo('result.json');f.size=8;t.addfile(f,io.BytesIO(b'complete'))
            self.assertEqual(archive_check(p),{'result.json'})
            (p/'evidence/result.json').write_bytes(b'replaced')
            with self.assertRaises(ValueError):archive_check(p)

    def test_unsafe_or_duplicate_archive_members(self):
        from environment.register_banked_admission_v1 import archive_check
        for names in (['../result.json'],['result.json','result.json']):
            with tempfile.TemporaryDirectory() as temp:
                p=Path(temp);(p/'evidence').mkdir();(p/'evidence/result.json').write_bytes(b'x')
                with tarfile.open(p/'evidence.tgz','w:gz') as t:
                    for n in names:
                        f=tarfile.TarInfo(n);f.size=1;t.addfile(f,io.BytesIO(b'x'))
                with self.assertRaises(ValueError):archive_check(p)


class Recovery(unittest.TestCase):
    def test_existing_launch_directory_is_never_replaced(self):
        from verification_components.register_build_v2.bank_job import launch
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            with patch('verification_components.register_build_v2.bank_job.Transport') as transport:
                with self.assertRaises(FileExistsError):launch([], 'unused', temp)
                transport.assert_not_called()

    def test_recovery_only_collects_existing_handle(self):
        from verification_components.register_build_v2.bank_job import recover, sha
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);(p/'plan.json').write_text(json.dumps(dict(packages=[dict(path='materials-00')])))
            identity=dict(plan_sha256=sha(p/'plan.json'))
            (p/'deployment.json').write_text(json.dumps(dict(request=dict(identity=identity,module='verification_components.register_build_v2.bank'))))
            with patch('verification_components.register_build_v2.bank_job.Transport') as transport, \
                 patch('verification_components.register_build_v2.bank_job.execution',return_value={'complete':True}):
                transport.return_value.collect.return_value=(p,dict(exit_code=0),'archive')
                self.assertEqual(recover('unused',p),{'complete':True})
                transport.return_value.launch.assert_not_called()
                transport.return_value.collect.assert_called_once()
                # A completed audit must never be silently rewritten.
                (p/'audit.json').write_text('{"complete":false}')
                with self.assertRaises(ValueError):recover('unused',p)


if __name__=='__main__':unittest.main()
