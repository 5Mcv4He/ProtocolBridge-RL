from copy import deepcopy
import unittest

from research.calibration_release import ROOT, behavior, join_pool, read, release


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.costs, cls.table, cls.features = release(
            ROOT, 'first-six reset finite repair checkers serial restored bitfold stimulus'.split(),
            'A1 A2 A3 A3b A4 B1 D1 C1 C2 B2 B3 C3 B4'.split())

    def test_quality_hold_and_recovery(self):
        self.assertEqual(len(self.table),88)
        self.assertEqual(sum(x['new'] for x in self.table),33)
        self.assertEqual(len(self.features),32)
        self.assertEqual(self.report['states']['quality_hold'],2)
        self.assertEqual(self.report['states']['pool_open'],51)
        self.assertEqual(sum(x['null'] for x in self.table),7)
        pool = read(ROOT/'pool-v10.json')
        pool['tasks'][0]['admission_sha256'] = ''
        with self.assertRaises(ValueError):
            list(join_pool(read(ROOT/'baseline.json'),pool,self.report,self.costs))

    def test_actual_test_and_same_response(self):
        row = read(ROOT/'restored/summary.json')['rows'][0]
        original = read(ROOT/'restored/exchange/census-b3-00/training/rollouts.jsonl')
        e = behavior(row,original)
        self.assertEqual(e['changed_after'],[dict(failed=4,changed=5,rechecked=True)])
        self.assertTrue(e['feedback_before_submit'])
        changed = deepcopy(original)
        changed['model_requests'][3]['prior_tool_results'] = []
        self.assertFalse(behavior(row,changed)['changed_after'])
        changed['model_requests'][-1]['prior_tool_results'] = []
        self.assertFalse(behavior(row,changed)['feedback_before_submit'])

    def test_stimulus_shared_control_build(self):
        r = self.costs['episodes']['census-b4-00']
        self.assertEqual(r['solve_and_terminal']['compile_calls'],1)
        self.assertEqual(r['solve_and_terminal']['simulation_calls'],5)
        self.assertEqual(r['heldout']['compile_calls'],0)
        self.assertEqual(r['heldout']['simulation_calls'],2)
        self.assertNotIn('reward',r['heldout'])
        self.assertNotIn('compile_wall_s',r['solve_and_terminal'])


class SealedWindow(unittest.TestCase):
    def test_public_reconciliation(self):
        results = ROOT/'results'
        snapshot = read(results/'map.json')
        m, c, table, behavior_rows = release(ROOT,snapshot['waves'],snapshot['blocks'])
        self.assertEqual(m,snapshot)
        self.assertEqual(c,read(results/'costs.json'))
        self.assertEqual(behavior_rows,read(results/'behavior.json'))
        import csv
        with (results/'tasks.csv').open() as f:
            self.assertEqual(list(csv.DictReader(f)),[{k:str(v) for k,v in row.items()} for row in table])
        seals = read(results/'closure.json')
        self.assertEqual(seals['tokens'],c['totals']['tokens'])
        self.assertEqual(set(seals['episodes']),set(c['episodes']))
        for k, item in seals['episodes'].items():
            self.assertEqual(item['tokens'],c['episodes'][k]['tokens'])
            self.assertLess(item['observed_start'],item['observed_seal'])
        w = read(ROOT/'window.json')
        self.assertLessEqual(seals['tokens'],w['reported_tokens_stop'])
        self.assertGreater(seals['tokens']+w['conservative_reserve_before_next_episode'],w['reported_tokens_stop'])
        review = read(results/'review.json')
        self.assertEqual(set(m['unreconciled']),set(review['stop']['planned_but_not_started']))
        self.assertEqual(set(m['research_only']),set(review['stop']['isolated']))
        self.assertEqual(set(review['terminal_failure_witnesses']),
                         {x['trial'] for x in behavior_rows if x['reward']==0})
        repairs = {x['trial']:x for x in behavior_rows if x['reward']==1 and x['received_failure_at']}
        self.assertEqual(set(repairs),set(review['reviewed_failure_to_success']))
        for key, r in repairs.items():
            self.assertTrue(r['changed_after'])
            self.assertEqual(r['final_public']=='PASS' and r['feedback_before_submit'],
                             review['reviewed_failure_to_success'][key]['public_recheck'])

    def test_figure(self):
        import xml.etree.ElementTree as ET
        figure = ET.parse('docs/diagrams/rollout-calibration.svg')
        data = read(ROOT/'results/map.json')
        verdict = {x['trial']:x['reward'] for x in read(ROOT/'results/behavior.json')}
        for name, task in data['tasks'].items():
            if task['actual'] != 5:
                continue
            group = figure.find(f".//*[@id='{name}']")
            condition, = task['conditions']
            self.assertEqual([e.get('href') for e in group.findall('{*}use')],
                             [{1:'#one',0:'#zero',None:'#none'}[verdict[t]] for t in condition['trials']])
            self.assertAlmostEqual(float(group.find('{*}rect').get('width')),
                                   0.32*condition['execution_s'],delta=0.051)
