import os
from pathlib import Path
from threading import Thread
import unittest

from research.phase_iii import exchange
from research.phase_v import clocked_disagreement as gap,donor_exclusion as exclusion


def events(pin):
    return [dict(tool='test',version=pin,status='PASS',delivered=True,request=1,
                 action=1,tokens=20,left=2),
            dict(tool='submit',version=pin,request=2,action=2)]


class SharedDraft(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = gap.clocked_entry.qualified()

    def test_donor_exclusions(self):
        path = exclusion.report.BASE/'exclusions.jsonl'
        rows = list(exclusion.read(path))
        result = exclusion.audit(rows)
        self.assertEqual((result['same_task_selected'],result['same_task_correct']),(75,72))
        self.assertEqual((result['initial']['correct'],result['initial']['all_correct']),(71,20))
        self.assertEqual((result['pair']['correct'],result['pair']['supported']),(0,104))
        rows[0]['pool'] += 1
        with self.assertRaises(ValueError):
            exclusion.audit(rows)

    def test_isolation_ledger(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path/'summary.jsonl').write_text('{}')
            with self.assertRaises(ValueError):
                exclusion.isolation(path)
        path = exclusion.report.BASE/'isolation.jsonl'
        row = gap.consume.single(gap.consume.authenticated(path,
            'f70337783099956692ca07bc0778425ab232ea2d5bd7e4965520d200d0c27cb8'))
        self.assertEqual(sum(row['outcomes'].values()),row['donors'])
        self.assertEqual(row['phase_views']['positive_for_review']['trial_overlap'],row['outcomes']['1->1'])
        for key in ('outside_reserve','outside_panels'):
            view = row['phase_views'][key]
            self.assertEqual(sum(view['activities'].values()),view['trials'])
            self.assertEqual((view['trial_overlap'],view['file_overlap']),(0,0))

    def test_lifecycle_controls(self):
        path = exclusion.report.BASE/'lifecycle.jsonl'
        rows = gap.consume.authenticated(path,
            '30b55ec240483164f6efd78810c724a620f33fd38bee79cba05b43c537d034c4')
        observed = set()
        for item,slot,_ in self.bank.catalog():
            for kind in ('own','opposite','draft'):
                r = next(rows)
                self.assertEqual((r['config'],r['problem'],r['control']),(item['config'],item['key'],kind))
                self.assertEqual((r['terminal'],r['heldout']),(int(kind=='own'),)*2)
                if kind=='draft':
                    self.assertEqual(r['source'],slot['initial'])
                if r['public']!=r['terminal']:
                    self.assertEqual(kind,'draft')
                    self.assertEqual(slot['parent_trial'],r['evidence']['witness']['trial'])
                    observed.add(slot['parent_trial'])
        self.assertIsNone(next(rows,None))
        self.assertEqual(observed,{gap.BURST,gap.ack_review.TRIAL})

    def test_unknown_disagreements_remain_blocking(self):
        _,slot,params = next(iter(self.bank.catalog()))
        h = slot['initial']
        with gap.review(slot,params[2],None):
            with self.assertRaises(ValueError):
                exchange.behavior(events(h),h,True,0)
        self.assertIs(exchange.behavior,gap.behavior)

    @unittest.skipUnless(os.environ.get('PB_IV'),'requires simulator')
    def test_review_bound_to_known_question_and_thread(self):
        prefix = Path(os.environ['PB_IV'])
        selected = 0
        for _,s,params in self.bank.catalog():
            if params[-1][2].name not in {'qualified_edge_both_clear_design_v1',
                                           'burst_audit_elastic_abort_scoreboard_v1'}:
                continue
            h = s['initial']
            blocked = []
            def unrelated():
                try:
                    exchange.behavior(events(h),h,True,0)
                except ValueError:
                    blocked.append(True)
            with self.assertRaises(ValueError):
                exchange.behavior(events(h),h,True,0)
            with gap.review(s,params[2],prefix):
                signals = exchange.behavior(events(h),h,True,0)
                self.assertTrue(signals['public_binary'])
                self.assertFalse(signals['repair_opportunity_chain'])
                t = Thread(target=unrelated)
                t.start()
                t.join()
                self.assertEqual(blocked,[True])
            self.assertIs(exchange.behavior,gap.behavior)
            with self.assertRaises(ValueError):
                gap.evidence(dict(s,verifier='drift'),params[2],prefix)
            with self.assertRaises(ValueError):
                gap.evidence(s,params[2]+' ',prefix)
            selected += 1
        self.assertEqual(selected,2)


if __name__=='__main__':
    unittest.main()
