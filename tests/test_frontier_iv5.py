from collections import Counter
from unittest import TestCase
from research.phase_iv5 import frontier,consumer,effects,brief


def item(trial, task, source='shared', **extra):
    return dict(dict(trial=trial,task=task,config=task,joint=source,family=task,status='followup',
                     reward=1,tokens=310,grade_seconds=.5,seconds=6.5,provider='deepseek',
                     model='deepseek-flash',reviewed=True,candidate=True),**extra)


class Frontier(TestCase):
    def test_exclusions(self):
        rows = [item('t','a',study_role='reserved'),item('u','a',config='aa'),
                item('v','b',public_gap=True),item('w','c',provider='qwen'),
                item('y','d',reward=None),item('x','e',status='archived')]
        audit = frontier.inspect(rows)
        self.assertEqual(audit['routes'],dict(quarantine=2,verify=1,offline=1,review_stop=1))
        self.assertEqual(audit['noncurrent_records'],dict(archived=1))
        with self.assertRaises(ValueError):
            frontier.inspect(rows+rows)

    def test_forecasts_and_isolation(self):
        rows = [item('t','a'),item('u','b'),item('v','c','separate')]
        limits = dict(tokens=2480,seconds=52,grade_seconds=4)
        for objective in ('benchmark','research','production'):
            result = frontier.choose(frontier.inspect(rows),objective,limits,quota=1)
            self.assertEqual(result['forecast'],limits)
            self.assertEqual(result['starts'],8)
            self.assertEqual({r['task'] for r in result['selected']},{'a','c'})
            self.assertEqual(result['deferred'],dict(isolation_quota=1))
            reduced = frontier.choose(frontier.inspect(rows),objective,dict(limits,grade_seconds=1))
            self.assertEqual(reduced['starts'],0)

    def test_adaptive_selection(self):
        items = list(consumer.read('workspace',set()))
        summary = effects.contrast('workspace',items)
        self.assertEqual(summary['blocks'],48)
        self.assertEqual([summary['arms'][i]['untested'] for i in (0,1)],[60,81])
        slots = list(brief.panel())
        self.assertEqual(len({s['trial'] for s in slots}),240)
        self.assertEqual(Counter(s['policy'] for s in slots),Counter(brief.POLICIES*60))
        self.assertFalse({s['task'] for s in slots}&{s['task'] for s in consumer.schedule('reserve')})
