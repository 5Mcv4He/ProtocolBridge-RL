"""A reservation refusal is neither a new response nor delivered feedback."""
import json
from unittest import TestCase

from research.phase_iv import budget,curtail


class Stop(TestCase):
    def test_prefix(self):
        cohort = 'scan-repair'
        meta = budget.v.read(budget.ROOT/(cohort+'.json'))
        planned = list(budget.order(cohort))
        with (budget.ROOT/(cohort+'.jsonl')).open() as f:
            docs = [json.loads(line) for line in f]
        self.assertEqual(planned,meta['plan']['plan_order'])
        self.assertEqual(planned[:len(docs)],[d['slot'] for d in docs])
        end = meta['curtailment']
        self.assertEqual(end['unstarted'],[s['trial'] for s in planned[len(docs):]])
        self.assertEqual(end['interrupted'],[d['slot']['trial'] for d in docs[-4:]])
        seen = set()
        for d in docs[-4:]:
            _,row = curtail.replay(d,seen)
            self.assertTrue(row['interrupted'])
            self.assertFalse(d['trace'][-1]['observation_delivered'])
            d['trace'][-1]['observation_delivered'] = True
            with self.assertRaises(ValueError):
                curtail.replay(d,set())
            d['trace'][-1]['observation_delivered'] = False
            d['interruption']['upper'] += 1
            with self.assertRaises(ValueError):
                curtail.replay(d,set())
