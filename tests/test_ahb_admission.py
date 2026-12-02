import json
import tempfile
import unittest
from pathlib import Path
from environment.ahb_admission_v1 import ROOT, RECEIPT_SOURCES, source_match, runtime_check
from environment.ahb_backend_v1 import sha


class AdmissionBinding(unittest.TestCase):
    def test_exact_dependency_set_is_required(self):
        rows={n:sha(ROOT/n) for n in RECEIPT_SOURCES}
        source_match(rows,RECEIPT_SOURCES)
        omitted=dict(rows);omitted.pop(next(iter(omitted)))
        with self.assertRaises(ValueError):source_match(omitted,RECEIPT_SOURCES)
        changed=dict(rows);changed[next(iter(changed))]='0'*64
        with self.assertRaises(ValueError):source_match(changed,RECEIPT_SOURCES)

    def test_config_and_raw_evidence_changes_invalidate_receipt(self):
        # This synthetic receipt tests integrity invalidation only. Real
        # qualification must use qualify() and actual archived execution.
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);cfg=p/'config.json';cfg.write_text('{}')
            raw=p/'raw.json';raw.write_text('{"observed":true}')
            receipt=p/'receipt.json';receipt.write_text(json.dumps(dict(
                schema='ahb-runtime-qualification-v1',qualified=True,
                sources={n:sha(ROOT/n) for n in RECEIPT_SOURCES},
                config_sha256=sha(cfg),evidence_files={str(raw):sha(raw)})))
            runtime_check(receipt,cfg)
            raw.write_text('{}')
            with self.assertRaises(ValueError):runtime_check(receipt,cfg)
            raw.write_text('{"observed":true}');cfg.write_text('{"changed":true}')
            with self.assertRaises(ValueError):runtime_check(receipt,cfg)
