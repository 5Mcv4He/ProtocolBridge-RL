from collections import Counter
from unittest import TestCase

from research.phase_iv6 import baseline, casts, descriptors, receipts, window_review as w
from research.phase_iv6.coverage import read


class Windows(TestCase):
    def test_first_window(self):
        index = w.DATA/'first.jsonl'
        with self.assertRaises(ValueError):
            list(baseline.collect(w.DATA,index,'0'*64))
        docs = {d['slot']['trial']:d for group in read(index)
                for d in read(w.DATA/group['batch']/'records.jsonl')}
        self.assertEqual(Counter(d['terminal']['reward'] for d in docs.values()),
                         {1:39,0:38,None:10})
        self.assertEqual(sum('submission' in d for d in docs.values()),81)
        measures = w.review()
        self.assertEqual(measures['submissions'],dict(same_event=37,different_event=4,
                                                     compile_rejected=2,vip_match=10))
        self.assertEqual(measures['controls'],dict(same_event=14,compile_rejected=2))

    def test_counter(self):
        for n in range(1,17):
            rows = list(descriptors.schedule((4094,11,4,n)))
            self.assertEqual(len(rows),3+4*((n+3)//4))
            self.assertEqual(rows[-2][1], '0'*17+'1')
            self.assertEqual(rows[-1][1], '0'*18)
            for j,(_,word) in enumerate(rows[1:-2]):
                row,col = divmod(j,(n+3)//4)
                self.assertEqual(int(word[1:13],2),(4094+11*row+4*col)%4096)

    def test_narrow_policy(self):
        p = casts.design.Contract('saturating_fir')
        def candidate(expr):
            return p.source('design').replace('endmodule', 'assign out_valid='+expr+'; endmodule')
        policy = casts.ConversionGrade(p).policy
        self.assertFalse(policy(candidate('$signed(valid)')))
        self.assertFalse(policy(candidate('$unsigned (valid)')))
        for invalid in ['$display(valid)','$signedExtra(valid)','$signed($random())','x.$signed(valid)']:
            self.assertTrue(policy(candidate(invalid)))

    def test_interruption_id(self):
        jobs = [dict(trial='A'),dict(trial='B'),dict(trial='C')]
        self.assertEqual(receipts.recovery_order(jobs,{'C','A'}),[
            dict(trial='supplement-A',incident='A'),dict(trial='supplement-C',incident='C')])
        with self.assertRaises(ValueError):
            receipts.recovery_order(jobs,['D'])
