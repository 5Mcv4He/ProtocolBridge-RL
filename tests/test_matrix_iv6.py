from unittest import TestCase
from research.phase_iv6 import matrix


class Coverage(TestCase):
    def test_service_versions_not_pooled(self):
        rows = [dict(config='q',model=model,provider='deepseek',reward=1,reviewed=True)
                for model in ('a','a','b')]
        x = matrix.summarize(rows)
        self.assertEqual((x['configurations'],x['service_cells'],x['at_least_three']),(1,2,0))

    def test_separate_prototypes_and_observations(self):
        proto = dict(activity='implementation',family='finite-uart-task-v1')
        observations = [dict(proto,status='paused',reward=1,reviewed=True,config='a'),
                        dict(proto,status='followup',reward=0,config='b',study_role='reserved')]
        cells = list(matrix.gaps(observations,[proto],{'a','b'}))
        self.assertEqual(len(cells),len({c['id'] for c in cells}))
        tx = cells[0]
        self.assertEqual(tx['history']['records'],2)
        self.assertEqual(tx['current_entry_evidence']['records'],0)
        self.assertEqual(tx['uncalibrated_starts'],1)
        self.assertIn('verify_current_entry',tx['gaps'])
        self.assertIn('build_or_qualify',cells[1]['gaps'])
        self.assertIn('pilot_required',next(matrix.gaps([], [proto],set()))['gaps'])

    def test_partition_views_keep_unknowns(self):
        rows = [dict(status='paused',family='fifo'),dict(family='fifo',reward=None),{}]
        views = matrix.Counter()
        for c in matrix.tables(rows):
            self.assertEqual(c['unknown']+c['binary']+c['null'],c['records'])
            views[tuple(c['view'])] += c['records']
        self.assertTrue(all(v==3 for v in views.values()))
        self.assertEqual(set(views),set(matrix.VIEWS))
