from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6.coverage import freeze
from research.phase_v import probe_wave as wave


class ProbeWaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = wave.index()

    def test_population(self):
        entries = self.entries
        self.assertEqual(len(entries),86)
        jobs = list(wave.schedule(entries))
        self.assertEqual(len(jobs),258)
        self.assertEqual(len({j['trial'] for j in jobs}),258)
        self.assertEqual(jobs,[j for _,block in wave.blocks(entries) for j in block])
        with TemporaryDirectory() as tmp:
            self.assertEqual(freeze(Path(tmp)/'enroll',jobs),
                             'caff79184b6f7b05d1ca0d44d0db3d22a1f92dc778f7fa708306840a04dbe8df')
        for a,b in zip(jobs[::2],jobs[1::2],strict=True):
            self.assertEqual(a['pair'],b['pair'])
            self.assertEqual(wave.control(entries[a['config']]),wave.control(entries[b['config']]))

    def test_budget_must_match(self):
        entries = dict(self.entries)
        key = next(iter(entries))
        bank,item,s,p = entries[key]
        modified = deepcopy(s)
        modified['limits']['tests'] += 1
        entries[key] = bank,item,modified,p
        with self.assertRaises(ValueError):
            list(wave.schedule(entries))

    def test_typed_parent_digests(self):
        from unittest.mock import patch
        bank = next(x[0] for x in self.entries.values() if x[0].stem=='cancellation')
        paths = list(wave.verifier_sources(bank))
        self.assertIn(bank.engine.model.DATA/'transfer.jsonl',paths)
        identity = deepcopy(bank.engine.Grade.identity())
        identity['parents'][0] = '0'*64
        with patch.object(bank.engine.Grade,'identity',return_value=identity):
            with self.assertRaisesRegex(ValueError,'parent deliveries'):
                list(wave.verifier_sources(bank))

    def test_control_membership(self):
        from research.phase_v import probe_results
        for entry in self.entries.values():
            self.assertTrue(probe_results.matches(entry,wave.control(entry)))

    def test_joins_and_outcomes(self):
        from collections import Counter
        from research.phase_v import probe_results as results
        counts = next(iter(results.table('summary')))['total']
        pairs = list(results.table('matched'))
        unresolved = list(results.table('unresolved'))
        self.assertEqual(len(pairs)*2,counts['n'])
        self.assertEqual(len({t for pair in pairs for t in pair['trials']}),258)
        self.assertEqual(Counter(p['result'] for p in pairs),
                         {'neither':118,'both':2,'blank':5,'supplied':4})
        self.assertEqual(len(unresolved),counts['null'])
        self.assertEqual(len({r['trial'] for r in unresolved}),65)
        self.assertEqual(sum(r['submitted'] for r in unresolved),45)
        self.assertEqual(counts['submitted'],counts['correct']+counts['failed']+45)
        self.assertEqual(len(list(results.table('requirements'))),91)
        self.assertEqual(next(iter(results.table('integration')))['census']['stage'],6001)
