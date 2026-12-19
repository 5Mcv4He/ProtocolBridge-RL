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

    def test_contract_features(self):
        from research.phase_iv5 import structure
        bank = structure.catalog()
        self.assertEqual(bank['io_envelope']['links_0_modes']['modes'],2)
        self.assertFalse(bank['io_envelope']['links_1_ideal']['clock_offset'])
        rows = [dict(phase='III',trial='r',family='sampled_receiver',task='sampled_spill_v1',
                     joint='joint')]
        rows.append(dict(rows[0],trial='z',task='patch',cohort='patch-study',origin='r'))
        structure.enrich(rows)
        self.assertEqual(rows[0]['engineering_object'],rows[1]['engineering_object'])
        self.assertEqual(rows[0]['complexity'],rows[1]['complexity'])
        rows[1]['joint'] = 'other'
        with self.assertRaises(ValueError):
            structure.enrich(rows)

    def test_weighted_summary(self):
        from research.phase_iv5 import structure
        source = json.loads((ROOT/'balance.json').read_text())
        result = json.loads((ROOT/'outcomes.json').read_text())
        self.assertEqual(source['launches'].items() <= result['totals'].items(),True)
        self.assertEqual(sum(c['records'] for c in source['by_role'].values()),3382)
        self.assertEqual(source['first_observed_configs'],669)
        with self.assertRaises(ValueError):
            structure.balance([dict(trial='duplicate',phase='IV.5')]*2)

class IndustrialLink(TestCase):
    def test_submission_identity(self):
        from research.phase_iv5.participation import link
        manifest = json.loads((ROOT/'industrial-sample.json').read_text())
        tables = {}
        rows = []
        for item in manifest['linked']:
            row = {k:item[k] for k in ('trial','phase','task','family')}
            row.update(source=item['digest'],submitted=True)
            for job in item['jobs']:
                name = job['file']
                if name not in tables:
                    tables[name] = json.loads((ROOT/(name+'.json')).read_text())
                record = tables[name][job['index']]
                if 'reward' in record:
                    row['reward'] = record['reward']
            rows.append(row)
        report = link(rows)
        for key in ('observations','linked','current_submissions','distinct_files','current_tasks'):
            self.assertEqual(report[key],manifest[key])
        with self.assertRaises(ValueError):
            link(rows+rows[:1])
        with self.assertRaises(ValueError):
            link(rows[1:])
        with self.assertRaises(ValueError):
            link([dict(rows[0],source='bad')]+rows[1:])
