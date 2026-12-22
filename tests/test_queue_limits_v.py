import os
from pathlib import Path
from unittest import skipUnless
from collections import Counter
from copy import deepcopy
from unittest import TestCase

from research.phase_v import capture_wave,diagnostic,edit_review,gap_delta,queue_budget as panel,queue_results as results,registry


class BudgetEvidence(TestCase):
    def test_matching(self):
        history = capture_wave.index()
        entries = panel.index()
        available = diagnostic.register(queue_budget=True)
        self.assertEqual(available.keys(),entries.keys())
        self.assertEqual({diagnostic.describe(e)['panel'] for e in available.values()},{'queue-budget'})
        with self.assertRaises(ValueError):
            diagnostic.register(host=True,queue_budget=True)
        jobs = list(panel.schedule(entries))
        self.assertEqual(len(entries),16)
        self.assertEqual(len(set(entries)&set(history)),8)
        self.assertEqual(len({j['trial'] for j in jobs}),48)
        self.assertEqual(Counter(Counter(j['config'] for j in jobs).values()),{3:16})
        for i in range(0,len(jobs),2):
            left,right = deepcopy(jobs[i]['slot']),deepcopy(jobs[i+1]['slot'])
            self.assertEqual({s['limits'].pop('tests') for s in (left,right)},{3,5})
            self.assertEqual(left,right)

    def test_budget_archive(self):
        facts = list(results.table('pairs'))
        rows = list(registry.query(study_role='queue_test_budget',latest=True))
        self.assertCountEqual([r['trial'] for r in rows],
                              [p[k]['trial'] for p in facts for k in ('three','five')])
        self.assertEqual(len(facts),24)
        self.assertTrue(all(not r['outside_panels'] for r in rows))
        self.assertTrue(all(r['industrial_check'] for r in rows if r['reward']==1))
        for r in facts:
            self.assertLessEqual(r['three']['used'],3)
            self.assertLessEqual(r['five']['used'],5)
        official = registry.report(latest=True)['by']['study_role']['standard']
        self.assertEqual((official['starts'],official['complete']),(610,609))
        self.assertEqual(gap_delta.summarize(list(gap_delta.rows(include_budget=True)))['matched_trials'],132)

    @skipUnless(os.getenv('PB_IV'),'Icarus prefix required')
    def test_unsubmitted_versions(self):
        facts = edit_review.audit(Path(os.environ['PB_IV']),budget=True)
        self.assertEqual((facts['trials'],facts['edits'],facts['any_pass']),(48,244,17))
        self.assertTrue(all(r['stop']=='action_limit' for r in facts['lost']))
        versions = [v for r in facts['lost'] for v in r['passing']]
        self.assertEqual(len(versions),4)
        self.assertFalse(any(v['tested'] for v in versions))
        self.assertEqual([v['actions_left'] for v in versions if v['executed_test']],[1,1])

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            registry.batches('unknown')
        entries = panel.index()
        entries.pop(next(iter(entries)))
        with self.assertRaises(ValueError):
            list(panel.schedule(entries))
