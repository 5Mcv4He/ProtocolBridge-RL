from unittest import TestCase

from research import activity_strata_v4 as study


class ConditionSeparation(TestCase):
    def test_mixed_records(self):
        result = study.analyze()
        self.assertEqual(result,study.read(study.NEXT/'strata.json'))
        groups = result['groups']
        self.assertEqual(result['totals']['starts'],84)
        self.assertEqual(result['totals']['binary'],78)
        self.assertEqual(result['totals']['untested_submissions'],26)
        self.assertEqual(result['totals']['retested_repair'],6)
        self.assertEqual(len(result['splits']),2)
        for split in result['splits'].values():
            self.assertEqual({groups[k]['key']['feedback'] for k in split},{'category','constraints'})
        self.assertEqual(sum(r['counts']['binary']>=2 for r in groups.values()),24)
        self.assertTrue(all(r['mixed']==bool(r['counts']['passed'] and r['counts']['failed'])
                            for r in groups.values()))

    def test_arms_must_match(self):
        plan = study.read(study.NEXT/'O-plan.json')
        r = study.read(study.NEXT/'O/results.json')['rows'][0]
        item = plan['episodes'][0]
        study.binding(r,plan,item)
        with self.assertRaises(ValueError):
            study.binding(r,plan,dict(item,feedback='category'))
        with self.assertRaises(ValueError):
            study.binding(r,dict(plan,max_tests=5),item)
        with self.assertRaises(ValueError):
            study.binding(dict(r,condition=dict(r['condition'],task='different')),plan,item)
