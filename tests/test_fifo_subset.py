from copy import deepcopy
import unittest

from scripts import activity_pool_v5 as pool
from task_families.fifo_subset_v1 import sweep, task
from task_families.diagnostics_v1.objects import predict


class Deletions(unittest.TestCase):
    def test_signal_order(self):
        keep,traces = sweep.unpack(0x8001, (32<<90)|1)
        self.assertEqual(keep,[0,15])
        self.assertEqual(traces,[(1,0)]+[(0,0)]*4+[(0,1)])
        for pair in [(0,0),(3,1<<12),(65536,0),(65535,1<<96)]:
            with self.assertRaises(ValueError):
                sweep.unpack(*pair)

    def test_obligations(self):
        design = sweep.design()
        self.assertEqual(design,sweep.read(sweep.PLAN))
        self.assertEqual(task.plan(),task.read(task.PLAN))
        self.assertEqual([len(task.target(g)) for g in task.GOALS],[6,10])
        for goal in task.GOALS:
            z,_,_,path,seq = task.parent(goal)
            c = z['contract']
            for name,raw,want in task.cases(goal):
                rows = task.parse(c,raw)
                self.assertEqual(task.deletion_only(seq,rows),want is not None)
                if want is None:
                    continue
                traces = [predict(c,rows,k) for k in sweep.LEGAL+sweep.controls(c)]
                result = sweep.score(c,goal,rows,traces)
                self.assertEqual(int(result['reward'] and len(rows)==len(task.target(goal))),want)
                if name=='original':
                    self.assertEqual(result['reward'],1)
                    self.assertEqual(raw,path.read_bytes())
                if name=='minimum':
                    self.assertEqual(result['distinct_signatures'],4 if goal=='detect' else 5)
        self.assertFalse(task.deletion_only([[1],[2],[1]],[[1],[1],[1]]))
        self.assertTrue(task.deletion_only([[1],[2],[1]],[[1],[1]]))

    def test_qualification(self):
        if not task.PROOF.exists():
            self.skipTest('Industrial gate pending')
        receipt = task.read(task.PROOF)
        task.qualify(receipt)
        for k,v in [('checked',0),('simulation_exit',1),('distinct_signatures',5)]:
            bad = deepcopy(receipt)
            bad['jobs']['detect']['minimum'][k] = v
            with self.assertRaises(ValueError):
                task.qualify(bad)
        for path in task.SDK.glob('*.json'):
            meta,_ = task.eligible(path.stem)
            with self.assertRaises(ValueError):
                pool.resolve(dict(runtime=task.RUNNER,source_files={},goal=path.stem,
                                  trials=[dict(task_id=meta['task_id'])]))
