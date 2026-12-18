import unittest

from research.cross_model_closure import MODELS, reconcile


class FinalPairs(unittest.TestCase):
    def setUp(self):
        self.matrix = [dict(condition=key,base=key,task=key,family='group',
                            trial=f'{key}-{i}-{k}',repeat=i,provider=k)
                       for i in (1,2,3) for key in ('review','keep') for k in MODELS]
        self.rows = {s['trial']:dict(s,reviewed=True,requests=2,tests=1,reported_tokens=12,
                        server_models=[MODELS[s['provider']]],cost={'undiscounted_micro_cny':10},
                        submitted=True,reward=1,verified_repair=False) for s in self.matrix}
        self.before = {s['trial']:dict(self.rows[s['trial']]) for s in self.matrix[:-2]}

    def run_report(self):
        return reconcile(self.matrix,self.before,self.rows,'review-3-qwen')

    def test_review_condition_removed_for_both_providers_all_waves(self):
        self.rows['keep-3-deepseek'].update(reward=None,submitted=False)
        r = self.run_report()
        self.assertEqual(r['providers']['deepseek']['null'],1)
        self.assertEqual(r['providers']['qwen']['pass'],1)
        self.assertEqual(r['sensitivity']['all_bases']['pairs'],3)
        self.assertEqual(r['sensitivity']['all_bases']['binary_pairs'],2)

    def test_historical_record_change(self):
        self.rows['keep-2-qwen']['reward'] = 0
        with self.assertRaisesRegex(ValueError,'prefix'):
            self.run_report()

    def test_missing_or_unconfirmed(self):
        self.rows['keep-3-deepseek']['requests'] = 0
        with self.assertRaisesRegex(ValueError,'Unaudited'):
            self.run_report()
        del self.rows['keep-3-deepseek']
        with self.assertRaisesRegex(ValueError,'missing position'):
            self.run_report()
