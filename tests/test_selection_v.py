from copy import deepcopy
import os
from pathlib import Path
import unittest

from research.phase_v import common_feedback as feedback,public_selection as blind
from research.phase_v import selection_report as report,neutral_bridge as bridge


class Selection(unittest.TestCase):
    def test_policy_receives_only_draft(self):
        def choose(spec,passes):
            calls = []
            def handle(request):
                calls.append(request)
                op = request['tool']
                if op=='read':
                    return {'content':spec if request['file']=='spec.md' else 'input'}
                if op=='test':
                    return {'status':passes.pop(0)}
                return {'status':'SUBMITTED' if op=='submit' else 'EDITED'}

            def propose(text):
                self.assertEqual(text,'input')
                return ['x','y','z']
            return blind.select(handle,propose,3),calls

        a,events = choose('rule a',['FAIL','PASS'])
        self.assertEqual((a,events),choose('rule b',['FAIL','PASS']))
        self.assertEqual(a[-1],blind.fingerprint('y'))
        self.assertEqual(choose('rule b',['FAIL']*3)[0][-1],blind.fingerprint('x'))
        with self.assertRaises(ValueError):
            choose('rule c',['ENV_ERROR'])

    def test_assignment_counts(self):
        r = report.experiment()
        for kind,first,adaptive,common in [('archive',30,72,50),('grammar',16,48,16)]:
            self.assertEqual([r[kind][k]['correct'] for k in ('first','adaptive','common')],
                             [first,adaptive,common])
            self.assertEqual(r[kind]['common']['all_correct'],0)

    def test_ranking_integrity(self):
        rows = deepcopy(report.data('original'))
        rows[0]['adaptive']['answer'] = 'unbound'
        with self.assertRaises(ValueError):
            report.profile(rows,'adaptive')

    def test_no_shared_drive_drift(self):
        schedules = feedback.schedules()
        self.assertEqual(len(schedules),136)
        self.assertEqual(len(report.data('controls')),136)
        missed = set()
        for r in report.data('controls'):
            self.assertEqual(schedules[r['task']][1],r['pair'])
            if not r['detected']:
                missed.add(r['task'])
        affected = {p.name for b,g,m,t in bridge.fixtures() for p in g}
        self.assertEqual(len(missed),8)
        self.assertEqual(affected,missed)

    def test_prior_responses(self):
        r = report.history(report.data('first'))
        self.assertEqual(r['assigned']['n'],648)
        self.assertEqual(r['before_feedback']['n'],642)

    @unittest.skipUnless(os.environ.get('PB_IV'),'requires simulator')
    def test_cross_tool_evidence(self):
        report.check(Path(os.environ['PB_IV']))


if __name__=='__main__':
    unittest.main()
