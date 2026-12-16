from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from research import cross_model_rffe as pins, cross_model_pin_checker as task
from research import cross_model_validation_report as report


class SampledMonitor(unittest.TestCase):
    def test_submissions(self):
        proof=task.read(task.BANK)
        for k in pins.SOURCES:
            submission=pins.submitted(k)
            self.assertEqual(pins.sha256(submission.encode()).hexdigest(),proof['samples']['rw'][k]['source'])
            self.assertEqual(proof['samples']['rw'][k]['frames'],['z'*11]*5)
        for mode,group in proof['samples'].items():
            for name,data in group.items():
                failures=[pins.mismatches(f,w) for f,w in zip(data['frames'],pins.expected(mode),strict=True)]
                self.assertEqual(failures,data['failed_checks'])
                self.assertEqual(any(failures),name not in ('shift','indexed'))

    def test_grammar(self):
        for fragment in ['','pin ==',')','()','foo','pin //','pin;','park oe','park (oe)',
                         "1'b0 || \u2602",'||pin','pin===','! '*129+'oe','(oe','pin)','pin\x00']:
            with self.subTest(fragment=fragment),self.assertRaises(ValueError):
                task.expression(fragment.encode())
        for good in [task.GOOD,task.ALT,task.START,'!(oe===pin)']:
            self.assertEqual(task.expression(good.encode()).replace(' ',''),''.join(good.split()))

    def test_no_simulator_for_invalid(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'bad.sv').write_text('pin;')
            r=task.Grader([],[]).grade(p/'bad.sv',p/'grade','public')
            self.assertIsNone(r['reward'])
            self.assertFalse(r['verification_complete'])

    def test_independent_truth(self):
        data=task.read(task.BANK)
        for mode,n in [('rw',820),('w1c',710)]:
            samples=list(task.rows(mode,data))
            self.assertEqual(len(samples),n)
            self.assertEqual(len(dict(samples)),160)
            for (park,released,want,oe,pin),valid in samples:
                if released=='1':
                    ok=oe=='0' and pin=='z'
                else:
                    ok=oe=='1' and pin==('0' if park=='1' else want)
                self.assertEqual(valid,int(ok))

    def test_lab_controls(self):
        root=task.ROOT
        proof=task.read(root/'pin-controls.json')
        self.assertEqual(proof['checker'],task.sha(Path(task.__file__)))
        self.assertEqual(proof['materials']['bank'],task.sha(task.BANK))
        for k,roles in proof['controls'].items():
            for role,r in roles.items():
                self.assertEqual(r['reward'],None if k=='syntax' else int(k in ('good','alternate')))
                if k=='optimistic':
                    self.assertGreater(r['unknown'],0)
        acceptance=task.read(root/'pin-native.json')
        self.assertEqual(acceptance['controls'],task.sha(root/'pin-controls.json'))
        self.assertEqual(acceptance['model_starts'],0)

    def test_schedule(self):
        data=report.aggregate(0)
        self.assertEqual(data,task.read(report.OUT/'results-00.json'))
        self.assertEqual(len(data['pending']),6)
