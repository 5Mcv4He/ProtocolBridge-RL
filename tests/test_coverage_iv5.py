import json
from pathlib import Path
from unittest import TestCase

from research.phase_iv5 import inventory, report

ROOT = Path('experiments/phase-iv5')


class Coverage(TestCase):
    def test_archives(self):
        rows = list(inventory.history())
        self.assertEqual(len(rows),451)
        self.assertEqual(len({r['trial'] for r in rows}),451)
        self.assertEqual(report.counts(rows)['reviewed'],406)
        self.assertEqual(report.counts(rows)['unknown'],4)

    def test_fixed_denominators(self):
        rows = [dict(phase='test', config='same', provider='p', model='m', reward=r)
                for r in (1,0,None)]
        summary = report.counts(rows)
        self.assertEqual(summary['raw_rate'],1/3)
        self.assertEqual(summary['binary_rate'],1/2)
        self.assertEqual(summary['metered'],0)
        rows.append(dict(rows[0],model='new'))
        old,new = report.stability(rows)
        self.assertAlmostEqual(old['pass_at'][2],2/3)
        self.assertEqual(new['pass_at'],{1:1})

    def test_public_counts(self):
        d = json.loads((ROOT/'summary.json').read_text())
        self.assertEqual(sum(z['records'] for z in d['stages'].values()),5008)
        self.assertEqual(sum(z['reviewed'] for z in d['stages'].values()),4930)
        self.assertEqual(sum(d['pairs']['all']['pairs'].values()),444)
        self.assertEqual(sum(d['starts'].values()),1471)
        missing = list(map(json.loads,(ROOT/'nulls.jsonl').read_text().splitlines()))
        self.assertEqual(len({z['config'] for z in missing}),29)
        self.assertEqual(sum(len(z['stops']) for z in missing),38)
        self.assertTrue(all(z['null']==z['records'] and not z['failed'] for z in missing))

    def test_primary_sensitivity(self):
        from research.phase_iv5 import historical
        data = json.loads((ROOT/'paired.json').read_text())
        self.assertEqual(sum(x['pairs'] for x in data['activities'].values()),429)
        for label in ('all','outside_router_hold','complete_traces_outside_hold'):
            panel = data[label]
            self.assertEqual(sum(panel['first'].values()),panel['pairs'])
            self.assertEqual(sum(panel['outcome'].values()),panel['pairs'])
            for r in panel['models'].values():
                self.assertEqual(sum(z['success'] for z in r['first'].values()),r['success'])
        self.assertEqual(data['all']['first']['PASS/PASS'],121)
        self.assertEqual(data['complete_traces_outside_hold']['pairs'],413)
        with self.assertRaises(ValueError):
            historical.panel([])
