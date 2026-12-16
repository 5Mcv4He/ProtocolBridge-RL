import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research import cross_model_lane_repair as lane


class LaneRepairTests(unittest.TestCase):
    def test_edit_space_and_observations(self):
        report = lane.report()
        self.assertEqual(report,lane.read(lane.LAB))
        self.assertEqual(report['changes'],dict(distinct={'4':112,'5':15},successful_rows={'8':15}))
        for name,want in [('qwen',[None,7,9,9,9]), ('deepseek',[None,None,None,10,10])]:
            self.assertEqual([a['pairs'] for a in report['pair'][name]['attempts']],want)

    def test_sufficient_out_of_scope_is_not_accepted(self):
        _,c,start = lane.seed(lane.ROOT)
        examples = lane.cases(c,start)
        for label in ('two_changes','size_change','shorter'):
            seq = examples[label]
            self.assertEqual(lane.outcomes(c,seq),5)
            with self.assertRaises(ValueError):
                lane.scope(c,start,json.dumps(seq).encode())
        with self.assertRaises(ValueError):
            lane.scope(c,start,json.dumps(examples['unaligned']).encode())

    def test_starter_is_source_only(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)/'starter'
            meta = lane.material(lane.ROOT,output)
            self.assertEqual(sorted(p.name for p in output.iterdir()),['spec.md','tests.json'])
            self.assertEqual(meta['starter'],lane.sha(output/'tests.json'))
            self.assertEqual(meta['spec'],lane.sha(output/'spec.md'))
            with self.assertRaises(FileExistsError):
                lane.material(lane.ROOT,output)
