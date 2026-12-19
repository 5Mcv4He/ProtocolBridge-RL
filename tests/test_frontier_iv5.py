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

    def test_production_keeps_full_holdout_group(self):
        limits = dict(tokens=5000,seconds=110,grade_seconds=12)
        rows = [item('a','held',study_role='reserved'),item('b','child'),
                item('c','other','separate'),item('d','untimed','new',seconds=None)]
        audit = frontier.inspect(rows)
        self.assertEqual(audit['routes']['measure_cost'],1)
        selection = frontier.choose(audit,'production',limits)
        self.assertEqual([r['task'] for r in selection['selected']],['other'])
        self.assertEqual(selection['deferred'],{'reserve_group':1})
        self.assertEqual(frontier.choose(audit,'research',limits)['starts'],8)
        with self.assertRaises(ValueError):
            frontier.inspect(rows+[item('e','other','unlinked')])

    def test_adaptive_selection(self):
        items = list(consumer.read('workspace',set()))
        summary = effects.contrast('workspace',items)
        self.assertEqual(summary['blocks'],48)
        self.assertEqual([summary['arms'][i]['untested'] for i in (0,1)],[60,81])
        slots = list(brief.panel())
        self.assertEqual(len({s['trial'] for s in slots}),240)
        self.assertEqual(Counter(s['policy'] for s in slots),Counter(brief.POLICIES*60))
        self.assertFalse({s['task'] for s in slots}&{s['task'] for s in consumer.schedule('reserve')})


class Eligibility(TestCase):
    def test_keep_conservative_split(self):
        from research.phase_iv5 import eligibility
        rows = [dict(item(key,key),phase='fixture',source=key,inherited=key,joint='a',
                     submitted=True) for key in 'abcd']
        rows[0].update(status='archived')
        rows[1].update(study_role='reserved')
        totals = dict(sessions=4,groups_before=4,detached=[('b','a')],
                      collisions=[dict(bytes=10,groups=['a','c']),dict(bytes=0,groups=['d','a'])])
        report,decisions = eligibility.review(rows,totals)
        self.assertEqual(report['positive_for_review'],2)
        self.assertEqual(report['sensitivity']['plus_nontrivial']['groups'],2)
        self.assertEqual(report['sensitivity']['all']['groups'],1)
        self.assertEqual(report['outside_reserve'],0)
        self.assertTrue(decisions[0]['original_flag'])
        rows[2]['joint']='other'
        with self.assertRaises(ValueError):
            eligibility.review(rows,totals)


class Prompts(TestCase):
    def test_public_evidence(self):
        rows = list(consumer.read('brief',set()))
        data = effects.indicators(rows)
        self.assertEqual(data['blocks'],20)
        self.assertEqual(sum(data['delivered'].values()),2105)
        self.assertAlmostEqual(data['contrasts']['counter']['equal_weight']['untested']['estimate'],.1)
        self.assertAlmostEqual(data['contrasts']['tested']['equal_weight']['untested']['estimate'],0)
        d = next(d for _,d in rows if d['slot']['policy']=='checked')
        event = d['trace'][0]['observation']
        event['current_public_tested'] = not event['current_public_tested']
        with self.assertRaises(ValueError):
            effects.prompt_receipts(d)


class HistoricalPanel(TestCase):
    def test_regraded_edits(self):
        from research.phase_iv5 import edges
        rows = list(consumer.read('prior',set()))
        self.assertEqual(len({d['slot']['reference_trial'] for r,d in rows}),72)
        results = edges.analyze(rows)
        events = Counter()
        for groups in results.values():
            for z in groups.values():
                events.update(z['edits'])
        self.assertEqual(events['valid_pairs'],750)
        self.assertEqual(events['first_resolved'],339)
        self.assertEqual(events['first_resolved_and_damage'],184)
        self.assertEqual(events['compared_deliveries'],200)
        with self.assertRaises(ValueError):
            edges.analyze(rows[:-1])
