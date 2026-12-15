import unittest
from itertools import product

from research.serial_truth_v3 import challenge, sides
from scripts.legacy_family_v3 import TARGETS, quality, read, sha, HOME
from scripts.activity_pool_v3 import _resolve


class CrossChecks(unittest.TestCase):
    def test_all_parity_orderings(self):
        self.assertEqual(len(sides()), 30)
        for kind in ('pulse','even','odd'):
            for order in product((0,1),repeat=4):
                rows = [(i,d,d ^ int(kind=='odd')) for i,d in enumerate(order)]
                result = challenge(rows, kind)
                self.assertTrue(result['canonical'])
                if len(set(order)) == 2:
                    self.assertEqual(result['outside_contract'], 0)
                else:
                    self.assertGreater(result['outside_contract'], 0)

    def test_legacy_source_bank_distinguished_from_standalone(self):
        design = read(HOME/'family-plan.json')
        for k,(rev,bad) in TARGETS.items():
            gate = quality(k)
            frozen = read(gate/'freeze.json')
            entry = design['cohorts'][k]
            self.assertEqual((entry['commit'], entry['freeze']), (rev,sha(gate/'freeze.json')))
            for label in ('reference', bad):
                f = gate/label/'result.json'
                self.assertEqual(sha(f),entry['controls'][label])
                self.assertNotEqual(read(f)['source_sha256'], frozen['files'][f'fixtures/task{k}/{label}.sv'])

    def test_no_inherited_runtime(self):
        item = dict(base='x', goal='g', task_id='t', runtime='unexpected')
        trial = dict(base_task_id='x',goal='g',runtime='wrong',trials=[dict(task_id='t')])
        with self.assertRaises(ValueError):
            _resolve(trial, [item])
        with self.assertRaises(ValueError):
            _resolve(dict(trial, goal='other'), [item])


class ReductionProof(unittest.TestCase):
    def test_deletion_feasibility(self):
        from research.fifo_restarts_v3 import minimal_indices, structure
        rows = [[1,10,0],[1,11,0],[1,12,0],[0,0,0],[3,13,10]]
        self.assertEqual(list(minimal_indices(rows,3)),[(0,1,2,4)])
        other = [[1,1,7],[1,2,7],[1,3,7],[0,0,1],[3,4,1]]
        self.assertEqual(structure(rows),structure(other))
        other[-1][-1] = 2
        self.assertNotEqual(structure(rows),structure(other))
        self.assertFalse(list(minimal_indices(other,3)))

    def test_semantic_groups(self):
        from research.fifo_restarts_v3 import mine
        z = mine()
        self.assertEqual(read(HOME/'fifo-restarts.json'),z)
        self.assertEqual(len(z['origins']),10)
        self.assertEqual(len(set(x['input_shape'] for x in z['origins'])),8)
