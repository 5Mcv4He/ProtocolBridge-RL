from collections import Counter
from copy import deepcopy
from unittest import TestCase

from research.phase_v import last_revision as review, registry


class Unsubmitted(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(review.reviewed())

    def test_all_stops(self):
        rows = self.rows
        expected = {r['trial'] for r in registry.query(latest=True,submitted=False)}
        self.assertCountEqual([r['trial'] for r in rows],expected)
        stats = review.summary(rows)
        self.assertEqual(stats['stop'],dict(action_limit=452,stop=7,length=1,
                                             public_infrastructure=4,response_incomplete=2))
        self.assertEqual(stats['limit'],dict(edit=357,read=58,test=37))
        self.assertEqual((stats['public_pass'],stats['received_pass']),(10,6))
        self.assertEqual(sum('source' in r for r in rows),457)
        self.assertEqual(sum(bool(r.get('industry')) for r in rows),6)

    def test_elapsed_feedback(self):
        rows = [r for r in self.rows if r['last_test']=='PASS']
        self.assertEqual(Counter((r['stop'],r['delivered']) for r in rows),
                         {('action_limit',False):4,('stop',True):3})
        last = next(r for r in rows if r['trial']=='queue-tests-v1-w3-07')
        self.assertTrue(last['tested'] and not last['informed'])
        self.assertEqual(last['off_terminal'],1)
        self.assertIsNone(registry.trace(last['trial'],latest=True)['record']['current_reward'])

    def test_revision_pairing(self):
        changed = deepcopy(self.rows)
        changed[0]['source'] = '0'*64
        with self.assertRaises(ValueError):
            review.compare(self.rows,changed)
        with self.assertRaises(ValueError):
            review.compare(self.rows,self.rows[:-1])

    def test_pin_controls(self):
        from research.phase_v import router_timeout as rt
        results = rt.audit()
        self.assertEqual(len(results),12)
        self.assertEqual(results['witness-candidate']['actual'],'1')
        cases = dict(rt.isolated())
        self.assertEqual(len(cases),15)
        failed = {k:r['index'] for k,r in cases.items() if r['status']=='counterexample'}
        self.assertEqual(failed,{'isolated-2-'+k:1 for k in ('original','gate_comparison','drop_extra')})
        for evidence,(_,vec,_),_ in rt.isolate():
            word = int(vec.splitlines()[1],2)
            self.assertEqual((word>>22&255,word>>20&3),(evidence['data'],evidence['take']))

    def test_aggregate(self):
        stats = review.summary(self.rows)
        self.assertEqual(stats['outcomes'],dict(fail=387,**{'pass':25},null=41,
                                                no_edit=9,inconclusive_simulation=4))
        self.assertEqual(stats['passing_final_test'],dict(seen=3,not_run=18,run_only=4))
