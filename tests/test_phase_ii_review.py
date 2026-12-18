import json
import unittest

from research.phase_ii.challenge import fifo_vectors, interpret
from research.phase_ii.review import ROOT, evaluate, load, reconcile, review
from research.phase_ii.transfer import transactions


class PinChecks(unittest.TestCase):
    def test_reject_vacuous_and_unbound(self):
        for log in ('', 'COMPLETE 0', 'DIFF 12 write 1 0', 'DIFF 1 write 1 1',
                    'DIFF 0 write 1 0\nCOMPLETE 12'):
            self.assertEqual(interpret(log,12)['status'],'inconclusive')
        self.assertEqual(interpret('DIFF 0 write 1 x',12)['status'],'counterexample')

    def test_wrap_and_lane_obligations(self):
        vectors = list(fifo_vectors(3))
        self.assertIn((1,0,1,0,3^128,1),vectors)
        tx = list(transactions(dict(transfer_bytes=[1,2,4],size=28,base=0x104)))
        self.assertTrue(any(v[4]==8 and v[2] and v[-1] and v[6]==7 for v in tx))
        self.assertEqual([v[2] for v in tx[-2:]], [1,0])
        self.assertEqual(tx[-1][-2],1)

    def test_partial_scope(self):
        row = dict(family='finite_ahb_apb_v1',submitted=True)
        v = evaluate(row,dict(status='counterexample',check='mapping'))
        self.assertEqual(v['address'],'FAIL')
        self.assertEqual(v['data'],'UNKNOWN')
        self.assertEqual(v['capacity'],'NOT_APPLICABLE')
        self.assertEqual(evaluate(row,dict(status='compile_error'))['data'],'NOT_EXECUTED')

    def test_frozen_cases(self):
        rows,_ = load()
        with (ROOT/'challenges.jsonl').open() as f:
            data=list(map(json.loads,f))
        result=reconcile(rows)
        self.assertEqual(len(result['details']),282)
        self.assertEqual(result['counts']['bounded'],8)
        self.assertEqual(result['counts']['consistent'],280)
        self.assertEqual(result['counts']['unresolved'],1)
        self.assertEqual(result['counts']['compile_rejection_reproduced'],1)
        self.assertEqual(result['counts']['icarus_negative'],343)
        self.assertEqual(result['counts']['icarus_legal'],104)
        bad=next(r for r in data if r['case']=='live_direction')
        bad['status']='pass'
        bad['observations']=32
        with self.assertRaises(ValueError):
            review(rows,data)
