from unittest import TestCase
from research.phase_iii import wave_review as review, wave_study as wave, wave_policy
from task_families.lin_sequence import catalog as cat, sim, model


class WaveTest(TestCase):
    def test_equivalence(self):
        bank = cat.pool()
        for c in cat.contract.family():
            cases,skip = cat.choices(c,bank[c.name])
            self.assertEqual(skip['reset'],'reference')
            for cmd,pins in sim.SIGNALS[c.kind].items():
                state = model.Device(c).power()
                self.assertEqual([k for k,b in zip(c.inputs,model.pins(c,state,cmd)) if b],
                                 [k for k in c.inputs if k in pins.split()])
        groups = list(cat.unique())
        self.assertEqual(len(groups),31)
        self.assertEqual(sum(len(group) for _,group in groups),44)
        self.assertEqual({len(w[0]) for w,_ in groups},{2,3,4})
        for signatures,members in groups:
            for case in members:
                self.assertEqual(case.objective(signatures[0]),'pass')
                self.assertEqual(case.objective(signatures[0][:-1]),'collision')
                self.assertIsNone(case.parse(b'["$finish"]'))
                self.assertIsNone(case.parse(b'["ack", 0]'))

    def test_qualification(self):
        evidence = wave.ROOT/'wave-controls.jsonl'
        records = [wave.json.loads(line) for line in evidence.read_text().splitlines()]
        self.assertEqual(review.check(records),dict(decisions=528,simulations=396))
        records[0]['observation']['distinct'] = 2
        with self.assertRaises(ValueError):
            review.check(records)

    def test_waveform(self):
        header = '$var reg 6 ! snapshot [5:0] $end\n$var reg 4 ? step [3:0] $end\n'
        samples = '#2\nb101 !\nb1 ?\n#7\nb10 ?\n'
        self.assertEqual(sim.sampled(header+samples,6,[2,7]),['000101']*2)
        for body in ('',samples.replace('#7','#8'),samples.replace('b101','b1x1')):
            with self.assertRaises(ValueError):
                sim.sampled(header+body,6,[2,7])

    def test_prospective(self):
        p = wave_policy.orders()
        self.assertEqual(len({frozenset(v[:9]) for v in p['ranking'].values()}),5)
