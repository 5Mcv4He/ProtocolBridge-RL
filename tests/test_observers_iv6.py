from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6 import observers as obs
from task_families.serial_observers import design,score


class SerialObservers(unittest.TestCase):
    def test_manifest_and_starts(self):
        bank = list(obs.catalog())
        self.assertEqual(len(bank),9)
        self.assertEqual(len({s['initial'] for s,*_ in bank}),9)
        self.assertEqual(len({s['spec'] for s,*_ in bank}),3)
        self.assertEqual(len({s['verifier'] for s,*_ in bank}),1)
        for slot,spec,src,c in bank:
            self.assertNotIn(src,spec)
            self.assertFalse(obs.SerialGrade(c).policy(src))
            self.assertTrue(obs.SerialGrade(c).policy(src.replace('endmodule','initial $finish; endmodule')))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'start'
            with self.assertRaises(ValueError):
                obs.materialize(dict(bank[0][0],bank='0'*64),path)
            _,files,_,_ = obs.materialize(bank[0][0],path)
            self.assertEqual(set(files),{'spec.md','target.sv'})
            with self.assertRaises(FileExistsError):
                obs.materialize(bank[0][0],path)

    def test_ack_window_boundaries(self):
        # Check the label with a countdown instead of reconstructing the stimulus.
        for stage in ('public','terminal','heldout'):
            remaining = target = 0
            for (rst,a,b,line),alarm in score.stream(next(design.targets()),stage):
                if rst:
                    target = remaining = expected = 0
                elif a or b:
                    expected = line != target
                    remaining = 10
                    target = a
                elif remaining>8:
                    expected = line == target
                    remaining -= 1
                else:
                    expected = remaining<=1 and line!=target
                    remaining = max(0,remaining-1) if line!=target else 0
                self.assertEqual(alarm,expected)

    def test_injection_on_every_read_slot(self):
        for swd,drive,last in ((True,range(2,38),38),(False,range(1,11),11)):
            pos = None
            faults = []
            for values,alarm in score.sweep(swd,score.Random(141)):
                if values[0]:
                    pos = None
                elif values[1 if swd else 2]:
                    pos = 0
                elif pos is not None:
                    pos += 1
                if alarm:
                    faults.append(pos)
            self.assertCountEqual(faults,[*range(last+1),*drive])

    def test_roles_and_mismatch(self):
        for contract in design.targets():
            streams = [score.material(contract,k)[1] for k in ('public','terminal','heldout')]
            self.assertEqual(len(set(streams)),3)
        for k in ('compile_error','simulation_timeout'):
            with self.assertRaises(ValueError):
                obs.verify(dict(control='silent'),dict(status=k))

    def test_evidence(self):
        from collections import Counter
        from research.phase_iv6 import serial_panel as panel
        docs = list(panel.records(panel.PANEL,panel.PIN,set()))
        self.assertEqual(len(docs),27)
        self.assertEqual(Counter(r['config'] for _,r,_ in docs).most_common()[0][1],3)
        self.assertEqual(len({r['config'] for _,r,_ in docs}),9)
        self.assertTrue(all(r['submitted'] and r['reviewed'] for _,r,_ in docs))
        self.assertEqual(Counter(r['origin'] for _,r,_ in docs if r['reward']==1),
                         {'repair':7,'compound':3})
        with self.assertRaises(ValueError):
            list(panel.records(panel.PANEL,'0'*64,set()))
