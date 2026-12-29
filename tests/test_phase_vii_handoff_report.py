from copy import deepcopy
import os
import unittest

from research.phase_vii.generalization import handoff_report as r, handoff_delta as d
from research.phase_vii.generalization import handoff_runner as runner
from research.phase_vii.generalization import handoff_tables as tables
from research.phase_vi.pipeline import read


class Evidence(unittest.TestCase):
    def test_event_migration(self):
        changes = d.changes({(0, 1), (1, 2)}, {(0, 2), (1, 2)})
        self.assertTrue(changes['first_removed'])
        self.assertEqual(changes['regressed'], 1)
        self.assertEqual(changes['retained'], 1)
        self.assertFalse(d.changes(set(), {(1, 2)})['first_removed'])

    def test_no_truncation(self):
        with self.assertRaises(ValueError):
            runner.evaluate('blind', 'edit', [])

    def test_tamper(self):
        job = next(r.load('first', r.OUT))
        r.validate('first', '712-base', job, {})
        for path, value in [(('result', 'weights'), 'other'),
                            (('result', 'plan', 'max_tokens'), 1),
                            (('result', 'rows', 0, 'text'), 'replaced'),
                            (('grade', 'rows', 0, 'passed'), not job['grade']['rows'][0]['passed'])]:
            broken = deepcopy(job)
            obj = broken
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            with self.assertRaises(ValueError):
                r.validate('first', '712-base', broken, {})

    def test_frozen_tables(self):
        results = r.report()
        self.assertEqual(read(r.OUT/'summary.json'), results)
        self.assertEqual((r.OUT/'tables.md').read_text(), tables.render(results))
        self.assertEqual(sum(v['by']['all']['n'] for v in results['groups'].values()),
                         results['cost']['evaluations'])

    @unittest.skipUnless(os.environ.get('IV'), 'Needs Icarus')
    def test_real_batch_score(self):
        job = next(r.load('replica', r.OUT))
        self.assertEqual(runner.evaluate('replica', 'edit', job['result']['rows'])['rows'],
                         job['grade']['rows'])

    def test_restart_guards(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from research.phase_vii.generalization.handoff_resume import prefix
        with TemporaryDirectory() as f:
            path = Path(f)
            line = dict(id='a', tokens=1, ids=[5])
            (path/'outputs.ndjson').write_text(json.dumps(line)+'\n')
            tasks = [dict(id='a'), dict(id='b')]
            self.assertEqual(prefix(path, tasks, 1), [line])
            with self.assertRaises(ValueError):
                prefix(path, tasks, 2)
            with self.assertRaises(ValueError):
                prefix(path, tasks[::-1], 1)

    def test_budget_and_coverage(self):
        from research.phase_vii.generalization.handoff_tool import PAIRS, PUBLIC
        self.assertEqual(PAIRS[:len(PUBLIC)], PUBLIC)
        pairs = PAIRS[len(PUBLIC):]
        self.assertEqual(len(pairs), 3*256)
        self.assertEqual(len({(pairs[i+1][1] >> 8, pairs[i+2][1] >> 8)
                              for i in range(0, len(pairs), 3) if pairs[i][0]}), 256)

    def test_distinct_implementations_and_repairs(self):
        raw = list(r.load('full', r.OUT))
        rows = [x for run in raw for x in run['grade']['rows']]
        fixed = [x for x in rows if x['errors'] == [0, 0] and int(x['id'].split('/')[2])]
        self.assertEqual(len(rows), 320)
        self.assertEqual(len(fixed), 12)
        self.assertEqual(sum(x['id'].startswith('credit/') for x in fixed), 11)
        repairs = list(r.load('insert', r.OUT))
        self.assertEqual(len(repairs), 51)
        passed = [x for x in repairs if x['updated']['errors'] == [0, 0]]
        self.assertEqual(len(passed), 7)
        self.assertTrue(all(x['id'].split('/')[2] == '0' for x in passed))
        data = list(r.load('bounded', r.OUT))
        def identities(role):
            return {(x['obj'], x['version'], x['candidate']) for x in data
                    if any(k == role for k, _, _ in x['uses'])}
        self.assertEqual(len(identities('direct')), 10)
        self.assertEqual(identities('direct'), identities('selected'))
