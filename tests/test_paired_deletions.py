from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.paired_subsequences_v1 import pairs, produce
from task_families.diagnostics_v1.objects import LEGAL, controls, predict


class DeletionPair(TestCase):
    def test_same_answer_and_separate_steps(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'new'
            produce(out)
            with self.assertRaises(FileExistsError):
                produce(out)
            z,_,_,selection = pairs.inputs()
            c = z['contract']
            targets = []
            for arm in ('coupled','separable'):
                rows = pairs.read(out/arm/'workspace/tests.json')
                valid = pairs.paths.masks(c,rows,['detect','isolate'])['detect']
                shortest = pairs.paths.graph(rows,valid)
                self.assertEqual(shortest['optimal_sequences'],1)
                self.assertEqual(shortest['minimum'],6)
                self.assertEqual(shortest['optimal_path_from_original'],arm=='separable')
                self.assertEqual(shortest['sufficient_first_deletions'],[5,6] if arm=='separable' else [])
                targets.append([rows[i-1] for i in shortest['minimum_masks'][0]])
                for name,r,_,_ in pairs.controls(rows,selection['sites']):
                    rule = pairs.read(pairs.PLAN)['cases'][arm][name]
                    if rule['reward'] is None:
                        self.assertFalse(pairs.scope.old.deletion_only(rows,r))
                        continue
                    traces = [predict(c,r,k) for k in LEGAL+controls(c)]
                    result = pairs.scope.sweep.score(c,'detect',r,traces)
                    self.assertEqual(int(result['reward'] and len(r)==6),rule['reward'])
                    if pairs.PROOF.exists():
                        job = pairs.read(pairs.PROOF)['jobs'][arm][name]
                        self.assertEqual(job['source_sha256'],rule['source'])
                        self.assertEqual(job['detected'],result['detected'])
            self.assertEqual(*targets)
