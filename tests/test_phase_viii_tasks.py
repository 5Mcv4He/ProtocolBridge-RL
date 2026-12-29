import os
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_viii import dev, tasks, study, oracle, verify, probes
from research.phase_vii.generalization import handoff as h


class Contracts(unittest.TestCase):
    def test_masks_orders_and_frozen_membership(self):
        for panel, n in [('reserve', 64), ('dev', 48)]:
            questions = tasks.cases(panel)
            self.assertEqual(len(questions), n)
            for key in ('plain', 'rows'):
                self.assertEqual(len(tasks.questions(panel, layout=key)['test']), n)
            for a,b in zip(questions[::2], questions[1::2]):
                self.assertEqual(a['draft'], b['draft'])
                self.assertNotEqual(a['reverse'], b['reverse'])
                if a['mask'] == 3:
                    other, = [x for x in questions if x['version'] != a['version'] and
                              x['obj'] == a['obj'] and not x['reverse'] and x['mask'] == 3]
                    self.assertEqual(a['draft'], other['draft'])
                    self.assertNotEqual(a['good'], other['good'])

    def test_controls(self):
        groups = {**tasks.training(), **tasks.diversity()}
        for name, rows in groups.items():
            self.assertEqual([x['answer'] for x in rows], [x['answer'] for x in groups['unique']])
            self.assertEqual(len(set(r['prompt'] for r in rows)), 64)
            self.assertEqual(len(set(r['starter'] for r in rows)), 16 if name=='shared' else 64)
            self.assertEqual([sum(x['mask']==j for x in rows) for j in range(4)], [16]*4)
        with self.assertRaises(ValueError):
            oracle.rule('test: not a supported conditional')
        row = tasks.training()['unique'][0]
        for low in ['not a or not b', 'a and b']:
            name, spec = oracle.rule(f'x: when sel is high, use c. Otherwise use {low}.')
            self.assertEqual(name, 'x')
            self.assertEqual(oracle.rule(tasks.instruction(name,spec,'rows'))[1], spec)
        self.assertIn(';', row['answer'])

    def test_editor_boundaries(self):
        t = tasks.cases('dev')[0]
        a,b = h.lines(t['good'], t['names'])
        self.assertIsNone(h.edit(t['draft'], t['names'], a+a))
        self.assertIsNone(h.edit(t['draft'], t['names'], a+b+'end'))
        self.assertIsNone(h.edit(t['draft'], t['names'], a+b.replace('pop','undeclared')))
        self.assertEqual(h.edit(t['draft'],t['names'], a+b),t['good'])
        with self.assertRaises(ValueError):
            verify.grade('dev','edit',[dict(id='bad',text='')])

    def test_schedule(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            jobs = study.prepare(root, 'first')
            self.assertEqual(jobs,study.prepare(root, 'first'))
            path = root/'first-test.json'
            path.write_text('{}')
            with self.assertRaises((ValueError, FileExistsError)):
                study.prepare(root, 'first')
        with self.assertRaises(ValueError):
            study.plan('rows', '712-varied')

    def test_value_of_information(self):
        hypotheses = dict(stale=[(0,)]*8, corrected=[(0,)]*7+[(1,)])
        correct = lambda i: hypotheses['corrected'][i]
        self.assertEqual(probes.select(hypotheses,correct,False), ('stale',[0,1],2))
        self.assertEqual(probes.select(hypotheses,correct,True), ('corrected',[7,0],1))
        self.assertEqual(probes.select(hypotheses,lambda _: (2,),True), (None,[7],0))

    @unittest.skipUnless(os.environ.get('IV'), 'Needs Icarus')
    def test_real_truth_and_pin_failures(self):
        data = tasks.diversity()
        self.assertEqual(len(oracle.validate(data)), 256)
        bad = deepcopy(data)
        bad['logic'][0]['mask'] ^= 1
        with self.assertRaises(ValueError):
            oracle.validate(bad)
        t = tasks.cases('dev')[6]
        a,b = h.lines(t['good'],t['names'])
        self.assertTrue(verify.assess('dev', t, a+'\n'+b, 'edit')['strict'])
        self.assertFalse(verify.assess('dev',t,b+'\n'+a,'edit')['strict'])
        self.assertFalse(verify.assess('dev', t,t['draft'],'full')['passed'])
        self.assertIsNone(verify.mismatches('dev', t, 'module nope();endmodule'))
