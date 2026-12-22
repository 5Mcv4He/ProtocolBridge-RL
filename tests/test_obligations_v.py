from pathlib import Path
import unittest
from research.phase_iv6.coverage import read
from research.phase_v import catalog,withdrawal,outcomes


class ObligationTests(unittest.TestCase):
    def test_earlier_frame_eligibility_is_insufficient(self):
        record = dict(config='case',phase='V',study_role='development',reviewed=True,
            task=next(iter(withdrawal.OBJECTS)),eligibility={'outside_panels':True},repair=True,
            joint='frame',source='bytes')
        for status in (None,'counterexample','pass'):
            result = catalog.evidence([dict(record,priority_check=status)])
            self.assertEqual(result['case']['review_files'],int(status=='pass'))

    def test_denominators(self):
        rows = [dict(submitted=s,current_reward=r,reward=o,current_repair=False,reviewed=True,
                untested=False,tokens=10,requests=2,config='a',source='same',joint='g')
                for s,r,o in [(True,0,1),(True,None,None),(False,None,None),(True,1,1)]]
        got = outcomes.rates(rows)
        self.assertEqual((got['launches'],got['submitted'],got['binary'],got['raw_success'],
            got['success'],got['submitted_null'],got['unsubmitted']),(4,3,2,2,1,1,1))
        self.assertIsNone(outcomes.rates([])['per_binary'])
        with self.assertRaises(ValueError):
            outcomes.rates([dict(rows[0],submitted=False)])

    def test_preserve_initial_flags(self):
        records = list(read(Path('experiments/phase-v/original.jsonl')))
        self.assertEqual(len({r['id'] for r in records}),91)
        self.assertEqual(sum('repetition_gap' in r['gaps'] for r in records),25)

    def test_repeated_config_has_multiple_historical_activities(self):
        from research.phase_v import supplement
        cell = next(r for r in read(Path('experiments/phase-v/deficits.jsonl'))
                    if r['config'].startswith('ed7d677cb5b49e75'))
        enrolled = [dict(cell,trial=t,status='current',reviewed=True,activity='module_repair')
                    for t in cell['trials']]
        other = dict(enrolled[0],trial='missing-original-scan-retry-0-019-A',activity='failure_repair')
        for history in [enrolled+[other],[other]+enrolled[::-1]]:
            parent = supplement.parents(history,[cell])[cell['config']]
            self.assertEqual(parent['activity'],'module_repair')
            self.assertIn(parent['trial'],cell['trials'])
        with self.assertRaises(ValueError):
            supplement.parents([enrolled[0],dict(enrolled[1],activity='failure_repair')],[cell])

    def test_real_evaluations_are_bound_to_seals(self):
        from research.phase_v import field_evidence as field
        root = Path('experiments/phase-v')
        measured = field.report(list(field.receipts(root)))
        self.assertEqual([measured],list(read(root/'supplement/coverage.jsonl')))
        self.assertEqual(measured['terminal']['with_logs'],92)
        self.assertEqual(measured['public']['simulation'],167)
