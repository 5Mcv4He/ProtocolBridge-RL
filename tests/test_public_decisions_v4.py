from copy import deepcopy
import unittest

from research import public_decisions_v4 as reviews


class PublicSelection(unittest.TestCase):
    def test_decisions(self):
        r = reviews.report()
        self.assertEqual(r,reviews.read(reviews.HOME/'public-decisions.json'))
        self.assertEqual(sum(n['trials'] for n in r['by_final'].values()),84)
        self.assertEqual(r['totals']['received'],sum(r['totals']['tests'].values()))
        self.assertEqual(sum(row['summary_only'] for row in r['rows']),1)
        no_test = r['by_final']['UNTESTED']
        self.assertEqual(no_test['exhausted']-no_test['exhausted_with_either'],15)
        repaired, = [row for row in r['rows'] if row['trial']=='av4-o-03']
        self.assertTrue(repaired['changed_after_pass'])
        self.assertEqual(repaired['final_public'],'PASS')
        self.assertFalse(repaired['checked_after_last_change'])

    def test_feedback_source_and_terminal(self):
        row = reviews.read(reviews.HOME/'D/results.json')['rows'][0]
        plan = reviews.read(reviews.HOME/'D-plan.json')['episodes'][0]
        for section,field,value in [('tests','received',False),('grade_audit','source_sha256','wrong'),
                                    ('tests','delivered',False),('tests','action',90)]:
            invalid = deepcopy(row)
            invalid[section][0][field] = value
            with self.assertRaises(ValueError):
                reviews.decision(plan,invalid)
        with self.assertRaises(ValueError):
            reviews.decision(plan,dict(row,final_sha256='stale'))

    def test_trace_identity(self):
        from research import fifo_public_novelty_v4 as fifo
        seen = set(),set(),set()
        actions = [('a',1,100),('a',1,100),('b',1,100),('c',2,100),('d',3,200)]
        self.assertEqual([fifo.classify(*v,seen) for v in actions],
                         ['new_alarms','same_bytes','same_rows','same_alarms','new_alarms'])
        r = fifo.report()
        self.assertEqual(r,fifo.read(fifo.HOME/'fifo-public.json'))
        self.assertEqual(r['checks'],102)
        self.assertEqual(r['focus_all_distinct'],9)
