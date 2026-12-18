"""Supplemental eligibility requires independent functional witnesses."""
import unittest

from research.phase_ii import coverage, half_reset as h


class HalfReset(unittest.TestCase):
    def test_control_accounting(self):
        receipts=coverage.read('half-open')
        checked=coverage.read('half-vcs')
        indexed={(r['task'],r['case']):r for r in receipts}
        self.assertEqual((len(receipts),len(indexed),len(checked)),(61,61,16))
        targets={r['task']:text for r,text,_ in h.aperture.targets() if h.aperture.conflict(text)}
        self.assertEqual(len(targets),3)
        for task,spec in targets.items():
            table=h.aperture.bounds(spec)
            params=dict(task_id=task,windows=[[x,y-x+1] for x,y in table],purpose='Recheck independent reset and write halves')
            revised=h.aperture.revise(spec,params)
            bench,vec,n=h.material(table)
            for case in (*h.LEGAL,*h.FAULTS):
                row=indexed[task,case]
                self.assertEqual((row['spec'],row['bench'],row['vectors']),
                                 tuple(map(h.fingerprint,(revised,bench,vec))))
                h.check_control(case,row,n)
        suspects={r['trial']:r for r in h.aperture.reconcile()['suspect']}
        for trial,r in suspects.items():
            row=indexed[r['task'],trial]
            self.assertEqual((row['source'],row['status']),(r['source'],'counterexample'))
        self.assertEqual({(r['task'],r['case']) for r in checked},
                         {(t,c) for t in targets for c in (*h.LEGAL,'bad_independent_handshake','bad_reset_half')}
                         | {(r['task'],k) for k,r in suspects.items()})
        for row in checked:
            self.assertEqual((row['compile_exit'],row['run_exit']),(0,0))
            previous=indexed[row['task'],row['case']]
            for k in ('source','bench','vectors','spec','status','observations','actual',
                      'expected','index','check'):
                self.assertEqual(previous.get(k),row.get(k),k)

    def test_wrong_cause_and_incomplete_results(self):
        bad=dict(status='counterexample',check='w_wait',expected='1',actual='0',index=0)
        for result in (bad,dict(status='compile_error'),dict(status='pass',observations=1),
                       dict(bad,check='cancelled_aw',actual='1')):
            with self.assertRaises(ValueError):
                h.check_control('bad_reset_half',result,2)
        with self.assertRaises(ValueError):
            h.check_control('reference',dict(status='pass',observations=1),2)
