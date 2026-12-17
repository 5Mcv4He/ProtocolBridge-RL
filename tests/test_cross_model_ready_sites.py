from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research import cross_model_ready_sites as task


class AcceptanceSites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = task.ROOT/'interruptions'/(task.TRIAL+'.json')
        cls.row = task.read(cls.path)
        cls.lab = task.read(task.ROOT/'ready-sites.json')

    def test_scripted_control_and_all_roles(self):
        self.assertEqual(task.sha(self.path), self.lab['interruption'])
        self.assertEqual(task.sha(task.BENCH), self.lab['bench'])
        self.assertEqual(sha256(task.SPEC.encode()).hexdigest(), self.lab['spec'])
        self.assertEqual(self.lab['new_model_calls'], 0)
        self.assertEqual(self.lab['changes_to_rewards'], 0)
        session = self.lab['controller']
        self.assertTrue(session['scripted'])
        self.assertEqual([a['status'] for a in session['tests']], ['FAIL','FAIL','INVALID','PASS'])
        for name,role in [('final','terminal'),('heldout','heldout')]:
            result = session[name]
            self.assertEqual(result['evaluation_role'],role)
            self.assertEqual(result['source_sha256'],session['tests'][-1]['source_sha256'])
            self.assertEqual(result['reward'],1)
            self.assertEqual(result['pin_sequences'],
                             [[p,w,a] for p in range(3) for w in ((0,) if p==2 else task.WAITS[role])
                              for a in task.ADDRESSES[1:3]])

    def test_single_site_fixes_are_insufficient(self):
        edits = task.variants(task.initial(self.row))
        self.assertEqual(len(set(edits.values())),8)
        for mask, text in edits.items():
            recorded = self.lab['results'][str(mask)]
            self.assertEqual(recorded['source'],sha256(text.encode()).hexdigest())
            self.assertEqual(recorded['unstable'],
                             [[s,a] for i,s in enumerate(task.SITES) if not (mask >> i) & 1
                              for a in task.ADDRESSES])
            self.assertEqual(len(recorded['pin_sequences']),14 if mask==7 else 0)

    def test_foreign_or_changed_trial(self):
        row = deepcopy(self.row)
        row['trace'][-1]['observation_delivered'] = True
        for changed in [row,dict(self.row,submitted=True),dict(self.row,reward=0),
                        dict(self.row,candidate='0'*64)]:
            with self.assertRaises(ValueError):
                task.initial(changed)

    def test_reject_before_compilation(self):
        grader = task.Grader(task.ROOT, ['nonexistent'], ['nonexistent'])
        with TemporaryDirectory() as tmp:
            file = Path(tmp)/'bridge.sv'
            file.write_text(grader.source+' ')
            result = grader.grade(file,Path(tmp)/'bad','terminal')
            self.assertIsNone(result['reward'])
            self.assertEqual(result['category'], 'invalid_submission')
            self.assertFalse(result['verification_complete'])
            with self.assertRaises(ValueError):
                grader.grade(file,Path(tmp)/'bad_role','unknown')
