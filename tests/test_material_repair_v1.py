"""Starter production guards; industrial witnesses are tested separately."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from task_families import material_repair_v1 as repair


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


class RepairMaterials(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.package = self.root / 'package'
        self.evidence = self.root / 'evidence'
        source = self.package / 'fixtures/bad_alias.sv'
        source.parent.mkdir(parents=True)
        source.write_text('module bridge; endmodule\n')
        (self.package / 'spec.md').write_text('Complete base contract.\n')
        put(self.package / 'contract.json', {'task_id': 'base'})
        put(self.package / 'task.json', {'negative_controls': ['fixtures/bad_alias.sv']})
        put(self.evidence / 'controls/result.json', {'rows': [{
            'source': 'fixtures/bad_alias.sv', 'label': 'control-03',
            'positive': False, 'accepted': True}]})
        self.grade = self.evidence / 'controls/control-03/result.json'
        put(self.grade, {'compile_exit': 0, 'reward': 0,
                        'category': 'transaction_functional_error',
                        'source_sha256': repair.sha(source)})
        (self.grade.parent / 'simulation.log').write_text('actual witness placeholder for unit fixture\n')
        self.admission = self.root / 'admission.json'
        self.config = self.root / 'config.json'
        put(self.admission, {})
        put(self.config, {})
        self.record = dict(package=str(self.package), control_evidence=str(self.evidence),
                           task_id='base', package_manifest_sha256='a' * 64,
                           runtime_qualification_sha256='b' * 64)
        self.mock = self.enterContext(patch.object(repair.ADAPTERS['apb_register_v2'],
                                                  'validate', return_value=self.record))

    def generate(self, name='bad_alias'):
        return repair.generate('apb_register_v2', self.admission, self.config,
                               name, 'repair_alias_v1', self.root / 'starter')

    def test_preserves_candidate_and_contract_without_claiming_runtime_admission(self):
        m = self.generate()
        p = self.root / 'starter'
        self.assertEqual((p / 'workspace/bridge.sv').read_bytes(),
                         (self.package / 'fixtures/bad_alias.sv').read_bytes())
        self.assertEqual(repair.read(p / 'contract.json'), repair.read(self.package / 'contract.json'))
        self.assertFalse(m['runtime_admitted'])
        self.assertFalse(m['new_functional_contract'])
        self.assertEqual(repair.validate(p, self.admission, self.config), m)
        (p / 'unexpected-private-input.json').write_text('{}')
        with self.assertRaises(ValueError):
            repair.validate(p, self.admission, self.config)

    def test_compile_timeout_and_environment_failures_are_not_defects(self):
        original = repair.read(self.grade)
        for changes in ({'compile_exit': 1}, {'category': 'test_timeout'},
                        {'category': 'infrastructure_error'}, {'reward': None}):
            put(self.grade, dict(original, **changes))
            with self.assertRaises(ValueError):
                self.generate()
            self.assertFalse((self.root / 'starter').exists())

    def test_positive_unlisted_and_path_controls_rejected(self):
        for name in ('reference', 'initial_template', '../bad_alias'):
            with self.assertRaises(ValueError):
                self.generate(name)
        with self.assertRaises(ValueError):
            repair.control('unqualified', self.admission, self.config, 'bad_alias')

    def test_changed_source_or_invalid_admission_cannot_supply_starter(self):
        (self.package / 'fixtures/bad_alias.sv').write_text('different candidate')
        with self.assertRaises(ValueError):
            self.generate()
        self.mock.side_effect = ValueError('source qualification stale')
        with self.assertRaises(ValueError):
            self.generate()

    def test_symlink_and_tampered_spec_rejected(self):
        self.generate()
        p = self.root / 'starter'
        (p / 'spec.md').write_text('different requirements')
        with self.assertRaises(ValueError):
            repair.validate(p, self.admission, self.config)
        (p / 'leak').symlink_to(self.config)
        with self.assertRaises(ValueError):
            repair.validate(p, self.admission, self.config)


if __name__ == '__main__':
    unittest.main()
