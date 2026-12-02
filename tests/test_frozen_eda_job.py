import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from environment.frozen_eda_job_v1 import relative, Transport
from environment.ahb_backend_v1 import verify_package
from task_families.ahb_to_apb_v1.generate import generate
from task_families.ahb_to_apb_v1.grade import sha

class FrozenJob(unittest.TestCase):
    def test_relative_artifacts_reject_escape(self):
        self.assertEqual(relative('grade/result.json'),'grade/result.json')
        for name in ('../secret','/abs','a/../b','a//b','a\nb',None):
            with self.assertRaises(ValueError):relative(name)
    def test_existing_handle_cannot_be_relaunched(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);cfg=p/'config.json';cfg.write_text(json.dumps(dict(host='unit-only',ssh_config='/unit',remote_root='/unit')))
            t=Transport(cfg);(p/'deployment.json').write_text('{}')
            with patch.object(t,'remote',side_effect=AssertionError('must not connect')):
                with self.assertRaises(ValueError):t.launch({},'x.y',[],p,{})
    def test_configuration_change_invalidates_transport_before_connection(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config.json';p.write_text(json.dumps(dict(host='unit-only',ssh_config='/unit',remote_root='/unit')));t=Transport(p)
            p.write_text('{}')
            with self.assertRaises(ValueError):t.check()
    def test_regeneration_rejects_manifest_omission_even_with_updated_digest(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'task';c=dict(task_id='a2p_binding_grade_v1',base=0x100c,size=4100,transfer_bytes=[1,2,4],delivery='rtl_implementation')
            generate(c,p);self.assertEqual(verify_package(p,sha(p/'manifest.json')),c)
            m=json.loads((p/'manifest.json').read_text());del m['files']['spec.md'];(p/'manifest.json').write_text(json.dumps(m))
            with self.assertRaises(ValueError):verify_package(p,sha(p/'manifest.json'))
