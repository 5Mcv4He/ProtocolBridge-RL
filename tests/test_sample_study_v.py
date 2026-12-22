from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json
import os

from research.phase_iv6.coverage import freeze
from research.phase_v import diagnostic, sample_scope as scope, sample_split as split
from research.phase_v import sample_metrics, sample_release as release


class HistoryStudy(TestCase):
    def test_parent_provenance_and_matched_conditions(self):
        sources = {}
        for name,count in zip(release.PANELS,(102,180,54,72),strict=True):
            entries,blocks = release.design(name)
            jobs = [j for n,b in blocks for j in b]
            self.assertEqual(len(jobs),count)
            self.assertEqual(len({j['trial'] for j in jobs}),count)
            self.assertEqual(set(Counter(j['config'] for j in jobs).values()),{3})
            for j in jobs:
                self.assertNotIn(j['trial'],sources)
                sources[j['trial']] = j
        for p in split.design.objects():
            if p.parent:
                self.assertEqual(sources[p.parent['trial']]['config'],p.parent['config'])
                self.assertEqual(p.source('draft'),p.parent['submission'])

    def test_scope_is_read_only_and_complete(self):
        entries = diagnostic.register(scope=True)
        self.assertEqual(len(entries),24)
        self.assertEqual(set(diagnostic.register(split=True)),set(split.index()))
        with self.assertRaises(ValueError):
            diagnostic.register(scope=True,samples=True)
        for p in scope.objects():
            self.assertEqual(scope.validate(p),len(p.program))
            self.assertEqual(len(scope.labels(p,p.repaired())['matches']),6)
            self.assertLess(len(scope.labels(p,p.source('draft'))['matches']),6)
            self.assertIn('invalid',scope.labels(p,'[false]'))
            with self.assertRaises(ValueError):
                p.parse(json.dumps([[0]*len(p.program)+[1],[0]*6]).encode())

    def test_no_repair_credit_for_omission(self):
        with self.assertRaises(ValueError):
            sample_metrics.scope_pairs([],[])
        with self.assertRaises(ValueError):
            release.verify_revision(dict(trial='t',config='c',submitted=True),dict(trace=[]),
                dict(trial='t',config='c',edits=[],final=None))

    def test_freeze_refuses_changed_session(self):
        entries,blocks = release.design('split')
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            plan = list(split.schedule(entries))
            plan[0]['trial'] = 'renamed'
            pins = dict(plan=freeze(folder/'enrollment.jsonl',plan))
            with self.assertRaisesRegex(ValueError,'Enrollment'):
                list(release.batches(folder,pins,blocks))

    def test_public_ledger(self):
        stats = release.table('results')
        counts = stats['all']
        self.assertEqual(counts['n'],408)
        self.assertEqual(counts['correct']+counts['failed']+counts['null'],408)
        self.assertEqual(counts['configs'],124)
        self.assertEqual(sum(a['n'] for a in stats['arms'].values()),408)
        self.assertEqual(stats['arms']['response_table']['correct'],0)
        self.assertEqual(stats['arms']['stimulus_search']['correct'],2)
        self.assertEqual(stats['industrial']['trials'],92)
        self.assertEqual(stats['industrial']['program_underlay'],52)
        self.assertEqual(release.table('integration')['census']['records'],17907+408)
        self.assertEqual(release.trace('sample-v1-w1-00')['audit']['reward'],1)
        with self.assertRaises(KeyError):
            release.trace('no-such-trial')

    def test_prediction_grade(self):
        if not os.getenv('PB_IV'):
            self.skipTest('Set PB_IV to run timed checks')
        for p in scope.objects():
            with TemporaryDirectory() as tmp:
                f = Path(tmp)/'stimulus.json'
                grader = split.Grade(p,Path(os.environ['PB_IV']))
                for text,reward in [(p.source('draft'),0),(p.repaired(),1),('[false]',None)]:
                    f.write_text(text)
                    self.assertEqual(grader.evaluate(f,'terminal')['reward'],reward)
