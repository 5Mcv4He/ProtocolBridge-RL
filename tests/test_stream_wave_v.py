import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import stream_delivery as release, stream_wave as wave, stream_replay as flow
from research.phase_iv6.coverage import freeze


class StreamWaveTests(unittest.TestCase):
    def test_enrollment_and_triples(self):
        entries = wave.index()
        jobs = list(wave.schedule(entries))
        self.assertEqual(len(jobs),228)
        self.assertEqual(len({j['trial'] for j in jobs}),228)
        self.assertEqual([j for _,block in wave.blocks(entries) for j in block],jobs)
        with TemporaryDirectory() as tmp:
            self.assertEqual(freeze(Path(tmp)/'plan',jobs),flow.PLAN)
        rows = []
        for j in jobs:
            if j['stem']!='stream':
                continue
            p = entries[j['config']][3]
            s = j['slot']
            rows.append(dict(j,role='scoreboard' if p.observer else 'device',reward=None,
                             spec=s['spec'],origin=s['origin'],initial=s['initial'],
                             first_correct=False,clean_first=False))
        groups = list(flow.triplets(rows))
        self.assertEqual(len(groups),72)
        self.assertFalse(any(g['correct'] for g in groups))
        with self.assertRaises(ValueError):
            list(flow.triplets(rows+[rows[0]]))
        with self.assertRaises(ValueError):
            list(flow.triplets(rows[1:]))

    @unittest.skipUnless(os.getenv('PB_IV'),'requires Icarus')
    def test_counterfactual_controls(self):
        prefix = Path(os.environ['PB_IV'])
        for entry in wave.index().values():
            bank,item,s,p = entry
            if s['origin']!='shared':
                continue
            self.assertFalse(flow.counterfactual(entry,p.source('primary'),prefix))
            mode = next(k for k in flow.stream_audit.design.RULES[p.family] if k!=p.mode)
            other = flow.stream_audit.design.Stream(p.family,mode,p.observer)
            self.assertEqual(flow.counterfactual(entry,other.source('primary'),prefix),[mode])
            change = flow.delta(p,'shared',p.source('alternate'),prefix)
            self.assertTrue(change['first_cleared'])
            self.assertEqual(change['remaining'],0)
            self.assertEqual(change['regressed'],0)

    def test_frozen_counts(self):
        s = next(release.table('summary'))
        self.assertEqual(s['matched']['shared/rewrite']['both'],9)
        self.assertEqual(len(list(release.table('triplets'))),72)
        self.assertEqual(sum(c['n'] for c in s['role'].values()),228)
        self.assertEqual(sum(c['correct'] for c in s['origin'].values()),106)
        self.assertEqual(sum(c['cleared_but_regressed'] for c in s['changes'].values()),24)
        data = next(release.table('integration'))
        self.assertEqual(data['census']['stage'],5743)
        self.assertEqual(len(list(release.table('requirements'))),91)
        self.assertEqual(sum(r['rows'] for r in release.table('extensions')),1422)
        self.assertEqual(next(release.table('industry'))['trials'],15)
