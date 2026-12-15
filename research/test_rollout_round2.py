import unittest
from research.rollout_round2 import behavior
from research.submission_guidance_v2 import REMINDER, prompt
from task_families.repair_conditions_v2 import observed_address


def action(n, source):
    return dict(tool='edit', index=n, sha256=source)


def case(edits, tests, final):
    return behavior(dict(actions=edits, tests=tests, final_sha256=final,
                         outcome=dict(submitted=bool(final),reward=1 if final else None),
                         grade_bound=bool(final), uses=[]))


class Calibration(unittest.TestCase):
    def test_reminder(self):
        args = ('bitfold.sv',20,4)
        self.assertEqual(prompt('B',*args),prompt('A',*args)+REMINDER)
        with self.assertRaises(ValueError):
            prompt('auto',*args)

    def test_exposure(self):
        fail = dict(action=3,sha256='a',status='FAIL',received=False)
        edits = [action(1,'a'),action(4,'b')]
        self.assertFalse(case(edits,[fail],'b')['review_fix'])
        fail.update(received=True)
        r = case(edits,[fail],'b')
        self.assertTrue(r['review_fix'] and r['submitted_untested'])
        self.assertFalse(r['rechecked'])

    def test_last_edit(self):
        ok = dict(action=2,sha256='a',status='PASS',received=True)
        edits = [action(1,'a'),action(3,'b'),action(4,'a')]
        r = case(edits,[ok],'a')
        self.assertTrue(r['delivered_pass'])
        self.assertFalse(r['rechecked'])
        self.assertTrue(case(edits[:1],[ok],None)['pass_lost'])
        self.assertFalse(case(edits[:2],[ok],'b')['delivered_pass'])

    def test_allowlist(self):
        log = 'UVM_ERROR file [PB_FUNCTION] APB mapping mismatch id=0 addr=0000000c/00000004 write=1/1 strobe=f/f'
        self.assertEqual(observed_address(log),' Observed APB address 0x0000000c, expected 0x00000004.')
        for bad in [log+' extra','UVM_ERROR prior\n'+log,log.replace('0c/','0x/'),log.replace('0c/','04/')]:
            with self.assertRaises(ValueError):
                observed_address(bad)

    def test_verified_chain(self):
        fail = dict(action=2,sha256='a',status='FAIL',received=True)
        passed = dict(action=4,sha256='b',status='PASS',received=True)
        changes = [action(1,'a'), action(3,'b')]
        self.assertTrue(case(changes,[fail,passed],'b')['verified_repair_chain'])
        self.assertFalse(case(changes+[action(5,'b')],[fail,passed],'b')['verified_repair_chain'])
        self.assertFalse(case(changes,[fail,dict(passed,received=False)],'b')['verified_repair_chain'])
        self.assertFalse(case(changes,[dict(fail,status='INVALID'),passed],'b')['verified_repair_chain'])


class Distribution(unittest.TestCase):
    def test_public_views_only(self):
        from research.round2_distribution import materials
        from research.rollout_round2 import records
        batches = ['reminder-first', 'reminder-second', 'checker-repair']
        trials = list(records(batches))
        starts = list(materials(trials))
        self.assertEqual(len(starts), 6)
        self.assertTrue(all(x['actual']==1 for x in starts))
        trials[-1]['initial'] = 'bad'
        with self.assertRaisesRegex(ValueError, 'binding'):
            list(materials(trials))

    def test_yield_denominators(self):
        from research.round2_distribution import compare
        from research.rollout_round2 import ROOT, records
        from research.calibration_costs import estimate
        waves = ['reminder-first', 'reminder-second']
        data = compare(list(records(waves)), estimate(ROOT, waves))
        self.assertEqual([x['actual'] for x in data], [6,6])
        self.assertEqual([x['one'] for x in data],[4,6])
        self.assertEqual([x['one_given_trusted_rate'] for x in data],[1,1])
        self.assertEqual([x['pass_lost'] for x in data],[2,0])
