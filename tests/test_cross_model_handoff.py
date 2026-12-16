import unittest
from copy import deepcopy

from research import cross_model_handoff as handoff, cross_model_io_review as io


class ServiceRestart(unittest.TestCase):
    def test_timeout_scope_requires_the_qualified_single_target_runtime(self):
        for domain in ('ahb_to_apb_v1', 'ahb_to_apb_banked_v1'):
            row = dict(kind='generated', family='finite_ahb_apb_v1',
                       runtime='environment.ahb_consumer_v3', domain=domain)
            self.assertTrue(handoff.bounded_ahb(row))
            for key in row:
                self.assertFalse(handoff.bounded_ahb(dict(row, **{key: 'other'})))
                self.assertFalse(handoff.bounded_ahb({k:v for k,v in row.items() if k!=key}))

    def setUp(self):
        self.slots = [dict(trial=str(i),provider=('deepseek','qwen')[i%2]) for i in range(16)]

    def test_previous_outage_can_leave_cross_service_gaps(self):
        states = ['review_required']+['sealed']*10+['review_required','sealed','pending','sealed','pending']
        self.assertEqual(handoff.candidate(self.slots,states,{'0'}),self.slots[11])
        for gap in (1, 9):
            bad = states.copy()
            bad[gap] = 'pending'
            with self.assertRaises(ValueError):
                handoff.candidate(self.slots,bad,{'0'})
        with self.assertRaises(ValueError):
            handoff.candidate(self.slots,states,set())
        with self.assertRaises(ValueError):
            handoff.candidate(self.slots,states,{'0','11'})

    def test_no_auto_rejoin_after_repeat_failure_or_later_start(self):
        states = ['sealed']*9+['review_required','sealed','review_required']+['pending']*4
        with self.assertRaises(ValueError):
            handoff.candidate(self.slots,states,{'9'})
        states[9]='sealed'
        states[13]='sealed'
        with self.assertRaises(ValueError):
            handoff.candidate(self.slots,states,set())


class TimingFailures(unittest.TestCase):
    def test_sign_and_corner_are_different_failures(self):
        values = dict(a=[110,410],b=[220,520],y=[-120,320],z=[-230,430])
        self.assertEqual(io.mismatches(values),[])
        values['z'][0] = -110
        self.assertEqual(io.mismatches(values),['z.min'])
        values['y'][0] = 120
        self.assertEqual(io.mismatches(values),['y.min','z.min'])

    def test_delivery_and_applied_value_must_match(self):
        report = io.analyze()
        self.assertEqual(report,io.read(io.OUT))
        self.assertEqual(report['totals']['measured'],9)
        self.assertEqual(report['totals']['invalid'],1)
        for key, entry in report['trials'].items():
            self.assertEqual(entry['checks']['terminal']['wrong_fields'],['y.min','z.min'])
            row = io.read(io.BASE/'training'/(key+'.json'))
            _, content, receipt = list(io.observed(row))[-1]
            altered = deepcopy(entry['checks']['terminal']['measurement'])
            altered['applied']['y'][0] += 1
            with self.assertRaises(ValueError):
                io.check(content,receipt,altered)


class PairedCoverage(unittest.TestCase):
    def test_both_sides_must_share_the_replicate(self):
        from research.cross_model_sweeps import distribution
        matrix = [dict(task='t',family='f',provider=k,condition='a',repeat=i,trial=f'{k}{i}')
                  for i in range(1,4) for k in ('deepseek','qwen')]
        records = {s['trial']:dict(s,reviewed=True,submitted=True,reward=1)
                   for s in (matrix[0],matrix[3],matrix[4],matrix[5])}
        records['qwen3'].update(reviewed=False,submitted=False,reward=None)
        expected = distribution(matrix,records)
        self.assertEqual(expected['by_family']['f']['one_sided'],2)
        self.assertEqual(expected['by_family']['f']['both_started'],1)
        self.assertEqual(expected['by_family']['f']['both_binary'],0)
        records['qwen3'].update(reviewed=True)
        self.assertEqual(distribution(matrix,records)['by_family']['f']['both_reviewed'],1)
        self.assertEqual(distribution(matrix,records)['by_family']['f']['both_binary'],0)
        records['qwen3'].update(submitted=True,reward=0)
        self.assertEqual(distribution(matrix,records)['by_family']['f']['both_binary'],1)
        records['qwen3'].update(repeat=1)
        with self.assertRaises(ValueError):
            distribution(matrix,records)
