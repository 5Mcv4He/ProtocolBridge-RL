from collections import Counter
from unittest import TestCase

from research.phase_iv6 import bank_check, scorecard
from research.phase_iv6.coverage import ROOT, read, digest


class Consolidated(TestCase):
    def test_denominators(self):
        sheet, = read(ROOT/'scorecard.jsonl')
        report, = read(ROOT/'current.jsonl')
        self.assertEqual(sheet['ledger'],scorecard.LEDGER)
        self.assertEqual(report['ledger'],scorecard.LEDGER)
        for metric,value in sheet['total'].items():
            self.assertEqual(value,report['current'][metric])
            for axis,groups in sheet['by'].items():
                self.assertEqual(sum(g[metric] for g in groups.values()),value,axis)
        self.assertEqual(sheet['selection']['outside'],report['eligibility']['outside_reserve'])
        self.assertEqual(sheet['selection']['files'],report['eligibility']['distinct_outside'])
        self.assertEqual(sheet['industrial']['live_terminal']['trials'],report['instruments']['terminal_trials'])
        self.assertEqual(sum(sum(g.values()) for g in sheet['renewed_by_historical_screen'].values()),143)
        self.assertEqual([sum(g['reviewed'].values()) for g in sheet['exposure'].values()],[1471,741,976])

    def test_no_binary_without_submission(self):
        with self.assertRaises(ValueError):
            scorecard.tally([dict(submitted=False,reward=0,repair=False)])

    def test_apb(self):
        path = ROOT/'apb-checks.jsonl'
        self.assertEqual(digest(path),'70b9f069a72f64d6ad472e7f56db7b63d729ea21664dfc16b2e9e351e1d1ff3e')
        rows = list(read(path))
        docs = {t:s for _,_,t,s,_ in bank_check.submissions()}
        self.assertEqual({x['case'] for x in rows if x['model']},set(docs))
        self.assertEqual(Counter(x.get('check','pass') for x in rows if x['model']),
                         {'ready':5,'readback':8,'pass':30})
        treatments = {}
        for r in rows:
            if r.get('research_parent'):
                t = r['research_parent']
                treatment = dict(bank_check.edits(t,docs[t]))[r['case']]
                self.assertEqual(bank_check.fingerprint(treatment),r['source'])
                self.assertFalse(r['model'])
                treatments[r['case']] = r.get('index')
        self.assertEqual(treatments,dict(count_first_wait=None,protect_reserved_only=2044,
                                        add_writable_only=4066,replace_lane=None))
