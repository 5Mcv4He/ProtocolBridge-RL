import json
import unittest
from unittest.mock import patch

from research.phase_viii import recycle as r


class DiagnosticQuestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = list(r.jobs())

    def test_pair_census(self):
        self.assertEqual(len(self.jobs), 95)
        questions = [p['question'] for job in self.jobs for p in job['parents']]
        self.assertEqual(len(questions), 141)
        self.assertEqual(len(set(questions)), 141)
        for job in self.jobs:
            self.assertEqual(sorted(r.pin(src) for src in job['sources'].values()), job['order'])

    def test_public_only(self):
        g = r.h.historical()['queue'][1]
        with patch.object(g.steps, 'material', wraps=g.steps.material) as fn:
            inputs, outputs, phase, rows = r.public_drives('historical', 'queue')
        fn.assert_called_once_with(g.c, 'public')
        self.assertEqual(phase, 'before')
        self.assertTrue(all(len(x) == sum(w for w, _ in inputs) for x in rows))
        tick = 'clk=1;'
        sample = 'if (a !== b)'
        old = r.bench(inputs, outputs, phase, len(rows))
        self.assertLess(old.index(sample), old.index(tick))
        inputs, outputs, phase, rows = r.public_drives('replica', 'alarm')
        new = r.bench(inputs, outputs, phase, len(rows))
        self.assertLess(new.index(tick), new.index(sample))
        self.assertEqual(rows[0], '1' + '0'*16)

    def test_question_rebuild(self):
        job = self.jobs[0]
        c = job['contract']
        _, outputs, _, _ = r.public_drives(c['panel'], c['obj'])
        width = sum(n for n, _ in outputs)
        event = dict(status='distinguished', edge=3, a='0'*width, b='1'*width)
        doc = json.loads(json.dumps(dict(version=r.VERSION, rows=[r.receipt(job, event)])))
        with patch.object(r, 'jobs', return_value=[job]):
            item, = r.questions(doc)
            self.assertEqual(set(item['public']), {'inputs','outputs','events','modules','instruction'})
            self.assertEqual(len(item['public']['events']), 16)
            self.assertEqual(item['role'], 'diagnostic_only')
            self.assertEqual(r.reward(item, item['target']), 1)
            self.assertEqual(r.reward(item, '3'), 0)
            doc['rows'][0]['witness']['edge'] = 4
            with self.assertRaises(ValueError):
                list(r.questions(doc))

    def test_inconclusive(self):
        job = self.jobs[0]
        with patch.dict(r.os.environ, IV='.'), patch.object(r, 'simulate') as call:
            call.return_value = dict(status='pass')
            self.assertEqual(r.compare(job), dict(status='no_public_witness'))
            call.return_value = dict(status='counterexample', check='unknown')
            self.assertEqual(r.compare(job), dict(status='unknown_output'))
            call.return_value = dict(status='simulation_timeout')
            with self.assertRaises(ValueError):
                r.compare(job)
