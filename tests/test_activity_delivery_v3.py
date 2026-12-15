import copy
import unittest

from scripts import sequence_acceptance_v1 as seq
from task_families.bridge_sites_v1 import task as sites
from task_families.bridge_sites_v1.acceptance import validate
from task_families.diagnostics_v3.pool import HOME, read, sha


class Delivery(unittest.TestCase):
    def test_site_receipts(self):
        for key in sites.SITES:
            meta = sites.material(key)[0]
            row = read(HOME/f'site-{key}-sdk.json')
            validate(key,meta,row)
            for defect in ('wrong_file','wrong_grade','old_evidence'):
                bad = copy.deepcopy(row)
                if defect=='wrong_file':
                    bad['terminal']['source_sha256'] = bad['jobs'][1]['source_sha256']
                if defect=='wrong_grade':
                    bad['terminal']['reward'] = 1
                if defect=='old_evidence':
                    bad['terminal']['handoff']['archive'] = bad['jobs'][0]['handoff']['archive']
                with self.assertRaises(ValueError):
                    validate(key,meta,bad)

    def test_probe_receipts(self):
        design = read(HOME/'sequence-sdk-plan.json')
        self.assertEqual(design['adapter'],sha(seq.__file__))
        for key in design['order']:
            meta = seq.runner(key).material(key)[0]
            row = read(HOME/f'sequence-{key}-sdk.json')
            seq.validate(key,meta,row)
            for defect in ('changed_source','reuse','scope','attempts'):
                bad = copy.deepcopy(row)
                jobs = bad['jobs']
                if defect=='changed_source':
                    jobs[0]['source_sha256'] = jobs[2]['source_sha256']
                if defect=='reuse':
                    jobs[3]['evidence_sha256'] = jobs[2]['evidence_sha256']
                if defect=='scope':
                    jobs[1]['reward'] = 0
                if defect=='attempts':
                    bad['model_inference_requests'] = 1
                with self.assertRaises(ValueError):
                    seq.validate(key,meta,bad)

    def test_insertion(self):
        from research.stateful_diagnosis_v3 import design, PLAN, REPORT
        frozen = read(PLAN)
        self.assertEqual(design(),frozen)
        receipt = read(REPORT)
        self.assertEqual(receipt['plan'],sha(PLAN))
        self.assertEqual([(j['detected'],j['distinct_signatures'],j['reward']) for j in receipt['jobs']],
                         [(4,5,1),(4,4,0),(5,6,1),(4,5,0)])
        for j in receipt['jobs']:
            row = frozen['examples'][j['episode']][j['variant']]
            self.assertEqual(row['detected'],j['detected'])
            self.assertEqual(row['distinct'],j['distinct_signatures'])
