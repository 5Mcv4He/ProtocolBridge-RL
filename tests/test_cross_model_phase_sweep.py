from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research import cross_model_resume as resume
from research import cross_model_word_phase as phase


class TimingAndBudget(unittest.TestCase):
    def test_every_fault_survives_an_unrelated_change(self):
        report=phase.read(phase.OUT)
        self.assertEqual(phase.verify(report),dict(compiled=18,runs=252))
        rows=report['results']
        for field in range(4):
            variant=''.join('0' if i==field else '1' for i in range(4))
            self.assertEqual({x for r in rows[variant]['cases'] for x in r['issues']},
                             {phase.DIMENSIONS[field]})
        self.assertEqual(rows['qwen_tested']['source'],phase.DIGESTS[1])
        broken=deepcopy(report)
        broken['results']['qwen_tested']['cases']=rows['qwen_submitted']['cases']
        with self.assertRaises(ValueError):
            phase.verify(broken)

    def test_budget_covers_supplemental_replies(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            original=root/'read-phase'
            original.mkdir()
            anchor=resume.cost_anchor(original)
            self.assertNotIn('supplemental_files',anchor)
            for name in ('validation','continuation','recovery','checker-retest'):
                session=root/name/'qwen-demo'
                session.mkdir(parents=True)
                f=session/'api-01.json'
                f.write_text('{}')
                new=resume.cost_anchor(original)
                self.assertNotEqual(anchor,new)
                self.assertIn(name,new['supplemental_files'])
                f.write_text('{"changed":1}')
                self.assertNotEqual(new,resume.cost_anchor(original))
                anchor=resume.cost_anchor(original)

    def test_two_error_cycles_without_completion(self):
        rows = [f'A {i} {int(i == 0)} {int(i in (1,2))} 0 0 {int(i>=3)} 0 0 0 0 0' for i in range(35)]
        observed = phase.check('\n'.join(rows+['A_DONE']), 0x100, 2, 3)
        self.assertEqual(observed['issues'], ['timeout', 'range'])


class DerivedDiagnostics(unittest.TestCase):
    def test_interrupted_simulations_do_not_receive_retroactive_rewards(self):
        from research import cross_model_ready as ready
        data = ready.read(ready.OUT)
        self.assertEqual(ready.verify(data)['runs'],32)
        row = next(iter(data['cases'].values()))['observed']['probes'][0]
        row['forced'][1] = '11'
        with self.assertRaises(ValueError):
            ready.verify(data)

    def test_minimum_bit_repairs_for_both_submitted_pairs(self):
        from research import cross_model_prefix_repair as repair
        data = repair.qualify()
        self.assertEqual(data,repair.read(repair.OUT))
        for service,limit in [('deepseek',3),('qwen',5)]:
            row = data['parents'][service]
            self.assertEqual(row['flips'],limit)
            self.assertEqual(row['controls']['minimal'],3)
            self.assertEqual(row['controls']['over_limit'],93)
            self.assertTrue(all(e['contract_stop'] is not None or e['monitor_stop'] is not None
                                for e in row['edits']))


class RepairAudit(unittest.TestCase):
    def test_scope_and_verified_public_results(self):
        from research import cross_model_repair_review as review
        s=review.read(review.cohorts.DIR/'scope.json')
        row,_=review.cohorts.extra(s['schedule'][0],s)
        review.inspect(s['schedule'][0]['parent'],row)
        next(iter(row['public'].values()))['source_sha256']='0'*64
        with self.assertRaises(ValueError):
            review.inspect(s['schedule'][0]['parent'],row)

    def test_recompute_classifications(self):
        from research import cross_model_repair_review as review
        data=review.review()
        self.assertEqual(data,review.read(review.OUT))
        self.assertEqual(sum(data['public'].values()),37)
        self.assertEqual(data['terminal']['not_submitted'],1)
        self.assertEqual(data['terminal']['pass'],1)

    def test_gate_receipts(self):
        from research import cross_model_cohorts as index
        scope=index.read(index.DIR/'scope.json')
        totals=index.gates(scope)
        self.assertEqual(sum(m['checked'] for m in totals.values()),1308)
        scope['gates']['trim-gate']='0'*64
        with self.assertRaises(ValueError):
            index.gates(scope)
