from unittest import TestCase

from research.phase_iv import scorecard as s,budget,delivery


class Denominators(TestCase):
    def test_dispositions(self):
        rows = [s.trial(r,d) for r,d in delivery.observations(['pixel-budget'])]
        result = s.summarize(rows)
        self.assertEqual((result['accepted'],result['candidate'],result['excluded_success']),(56,54,2))
        self.assertEqual(result['unjudged'],15)
        self.assertEqual(result['failed'],41)
        self.assertEqual(result['final_state']['unsubmitted'],112-result['submitted'])
        self.assertEqual(result['untested'],sum(v for k,v in result['final_state'].items()
                                                if k.startswith('unseen_')))
        meta = budget.v.read(budget.ROOT/'pixel-budget.json')
        self.assertEqual(result['tokens'],meta['cost']['tokens'])
        self.assertEqual(result['scenario_cny'],meta['cost']['peak_estimate_micro_cny']/1e6)
        failures = s.summarize([r for r in rows if not r['submitted']])
        self.assertIsNone(failures['tokens_per_correct'])
        self.assertIsNone(failures['raw_success_per_binary'])
        self.assertIsNone(failures['raw_success_per_submission'])
        self.assertEqual(failures['raw_success_per_launch'],0)

    def test_published_totals(self):
        from copy import deepcopy
        from research.phase_iv import publication
        data = budget.v.read(budget.ROOT/'publication.json')
        self.assertEqual(publication.reconcile(data),data)
        for field in ('requests','tokens','launches','scenario_cny'):
            wrong = deepcopy(data)
            wrong['cohort']['page-path'][field] += 1
            with self.assertRaises(ValueError):
                publication.reconcile(wrong)

    def test_counts_from_public_responses(self):
        import hashlib
        import json
        from collections import Counter
        table = budget.v.read(budget.ROOT/'publication.json')
        seen = set()
        for name, row in table['cohort'].items():
            sums = Counter()
            with (budget.ROOT/(name+'.jsonl')).open() as f:
                for line in f:
                    raw = json.loads(line)
                    key = raw['slot']['trial']
                    self.assertNotIn(key,seen)
                    seen.add(key)
                    sums['launches'] += 1
                    reward = raw['terminal']['reward']
                    sums[{None:'unjudged',1:'accepted',0:'failed'}[reward]] += 1
                    if 'submission' in raw:
                        sums['submitted'] += 1
                        digest = hashlib.sha256(raw['submission'].encode()).hexdigest()
                        self.assertEqual(digest, raw['audit']['source'])
                    else:
                        self.assertIsNone(reward)
                    for c in raw['calls']:
                        self.assertEqual(c['response']['model'],'deepseek-flash')
                        usage = c['response']['usage']
                        sums['requests'] += 1
                        sums['cache'] += usage['prompt_cache_hit_tokens']
                        sums['output'] += usage['completion_tokens']
                        sums['tokens'] += usage['prompt_tokens']+usage['completion_tokens']
            for field in ('launches','accepted','failed','unjudged','submitted',
                          'requests','cache','output','tokens'):
                self.assertEqual(sums[field],row[field],(name,field))
        self.assertEqual(len(seen),table['all']['launches'])
