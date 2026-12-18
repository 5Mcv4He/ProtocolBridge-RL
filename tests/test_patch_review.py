import json
from unittest import TestCase
from research.phase_iii import patch_study as study, patch_sat as sat


class RegressionTasks(TestCase):
    def test_inputs_and_certificates(self):
        for t in study.tasks.selected():
            for bad in (b'null',b'[true]',b'["launch","launch"]',b'["x"]',b'{}',b'\xff'):
                self.assertIsNone(t.parse(bad))
            self.assertEqual(t.parse(t.encode(t.target).encode()),t.target)
            for x in range(1<<t.width):
                self.assertEqual(study.verify.direction(t,x),t.result(x))
            self.assertLess(t.minimum,max(t.changes.values()))
            self.assertEqual(t.spec(True).split('The minimum')[0],t.spec(False).split('\n\nReturn one')[0]+'\n')

    def test_controls(self):
        checks = study.v.read(study.ROOT/'patch-controls.json')
        report = study.gate(**checks)
        self.assertEqual((report['languages'],report['selected'],report['words']),(46,18,24320))
        checks['controls'][1]['grade']['cause'] = 'pass'
        with self.assertRaises(ValueError):
            study.gate(**checks)

    def test_independent_sat(self):
        rows = [json.loads(s) for s in (study.ROOT/'patch-sat.jsonl').read_text().splitlines()]
        self.assertEqual(sat.audit(rows)['negative'],6)
        rows[1]['source'] = rows[0]['source']
        with self.assertRaises(ValueError):
            sat.audit(rows)

    def test_balanced(self):
        slots = list(study.tasks.allocation())
        self.assertEqual(len(slots),72)
        for a,b in zip(slots[:36],slots[36:],strict=True):
            self.assertEqual((a['initial'],a['task'],a['verifier']),(b['initial'],b['task'],b['verifier']))
            self.assertNotEqual(a['spec'],b['spec'])

    def test_results(self):
        rows = list(study.audit(study.ROOT/'patch-study'))
        results = study.compare(rows)
        self.assertEqual([results[k]['success'] for k in 'AB'],[8,14])
        self.assertEqual(sum(results['net_per_pair_of_circuits'].values()),18)
        with self.assertRaises(ValueError):
            study.compare(rows[:-1])
