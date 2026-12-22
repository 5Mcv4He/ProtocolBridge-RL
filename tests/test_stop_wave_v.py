import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6.coverage import freeze
from research.phase_v import stop_wave as wave, stop_results as study


class StopStudyTests(unittest.TestCase):
    def test_original_frontier(self):
        cases = list(study.transfer())
        self.assertEqual(len(cases),16)
        self.assertEqual(sum(c['solves'] for c in cases),3)
        self.assertEqual(len({c['problem'] for c in cases}),8)
        self.assertTrue(all(c['optimum']<=c['actual'] for c in cases))

    def test_early_late_and_invalid(self):
        for p in wave.design.objects():
            best = wave.design.oracle(p)
            self.assertEqual(best,wave.design.independent(p))
            self.assertEqual(study.measure(p,best)['result'],'exact')
            self.assertEqual(study.measure(p,[1]*len(best))['result'],'early')
            full = p.parse(p.source('full').encode())
            self.assertEqual(study.measure(p,full)['result'],'late')
            for wrong in (b'[]',json.dumps([True]*len(best)).encode(),b'[0]',b' '*129):
                with self.assertRaises(ValueError):
                    p.parse(wrong)

    def test_frozen_pairs(self):
        entries = wave.index()
        jobs = list(wave.schedule(entries))
        self.assertEqual(len(entries),16)
        self.assertEqual(len({j['trial'] for j in jobs}),48)
        self.assertEqual(jobs,[j for _,batch in wave.blocks(entries) for j in batch])
        with TemporaryDirectory() as tmp:
            self.assertEqual(freeze(Path(tmp)/'roster',jobs),study.PLAN)
        for a,b in zip(jobs[::2],jobs[1::2],strict=True):
            self.assertEqual(a['pair'],b['pair'])
            self.assertEqual(wave.control(entries[a['config']]),wave.control(entries[b['config']]))

    def test_starter_collision_and_delivery(self):
        from research.phase_v import diagnostic
        entries = diagnostic.register(stopping=True)
        self.assertEqual(set(entries),set(wave.index()))
        with self.assertRaises(ValueError):
            diagnostic.register(stopping=True,adaptive=True)
        summary = next(iter(study.table('summary')))
        self.assertEqual(study.shortcuts(),summary['shortcuts'])
        self.assertEqual(summary['shortcuts']['delayed_instructions'],{'0':38,'4':1})
        self.assertEqual(summary['shortcuts']['neighbor_solved'],0)
        self.assertEqual(summary['shortcuts']['full_lookup'],5)
        self.assertEqual(summary['total']['n'],48)
        self.assertEqual(summary['total']['correct'],2)
        self.assertEqual(len(list(study.table('matched'))),24)
        self.assertEqual(len(list(study.table('requirements'))),91)
        self.assertEqual(next(iter(study.table('integration')))['census']['stage'],6049)
