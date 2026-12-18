from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.phase_iii import routing_gate as gate,routing_study as study
from research.phase_iii.exchange import v


class RouterAmendment(TestCase):
    def test_terms(self):
        slots = list(study.allocation())
        self.assertEqual(len({s['task'] for s in slots}),5)
        self.assertEqual(sum(s['origin']=='late_data' for s in slots),1)
        r = v.read(gate.ROOT/'router-qualification.json')
        r[0]['checked'] -= 1
        with self.assertRaisesRegex(ValueError,'Unbalanced'):
            study.qualifications(r)
        r = v.read(gate.ROOT/'router-recheck.json')
        r[1]['paired_checks']['cancel_w']['index'] += 1
        with self.assertRaisesRegex(ValueError,'Historical drift'):
            study.history(r)

    def test_unbound_or_ambiguous_pin_log(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            for n in ('dut.sv','monitor.sv','input.mem','compile.log','run.log'):
                (p/n).write_text('COMPLETE 3\n' if n=='run.log' else n+'\n')
            h = v.sha(p/'dut.sv')
            material = ('monitor.sv\n','input.mem\n',3)
            r = dict(compile_exit=0,run_exit=0,source=h,bench=v.sha(p/'monitor.sv'),
                     vectors=v.sha(p/'input.mem'),compile_seconds=1,run_seconds=1,
                     compile_sha256=v.sha(p/'compile.log'),run_sha256=v.sha(p/'run.log'),
                     status='pass',observations=3)
            v.save(p/'result.json',r)
            self.assertEqual(gate.confirm(p,h,material)['status'],'pass')
            (p/'run.log').write_text('COMPLETE 3\nDIFF 1 pin a b\n')
            with self.assertRaisesRegex(ValueError,'Unbound'):
                gate.confirm(p,h,material)
            v.save(p/'result.json',dict(r,run_sha256=v.sha(p/'run.log')))
            with self.assertRaisesRegex(ValueError,'Inconclusive'):
                gate.confirm(p,h,material)
