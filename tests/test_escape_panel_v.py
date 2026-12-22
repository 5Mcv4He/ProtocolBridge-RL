from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import escape_panel as panel


class PairedPanel(unittest.TestCase):
    def test_assignments(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/'assignments'
            panel.prepare(root)
            index = panel.inputs(root)
            self.assertEqual(len(index),132)
            answers = Path(tmp)/'answers'
            answers.mkdir()
            key = next(iter(index))
            (answers/(key+'.json')).write_text('{}')
            records = list(panel.assess(index,answers,None))
            data = panel.summarize(records)
            self.assertEqual(data['views']['paired']['categories'],{'invalid_submission':1,'missing':65})
            self.assertEqual(data['paired_then_single']['total'],66)
            self.assertEqual(data['paired_then_single']['both_binary'],0)
            (answers/'unexpected.json').write_text('null')
            with self.assertRaises(ValueError):
                list(panel.assess(index,answers,None))
            (root/key/'spec.md').write_text('altered')
            with self.assertRaises(ValueError):
                panel.inputs(root)

    def test_denominators(self):
        rows = [dict(meta,submitted=True,category='control',reward=int(meta['side']==0 or meta['view']=='single'))
                for meta,_ in panel.roster()]
        stats = panel.summarize(rows)
        self.assertEqual(stats['views']['paired']['success'],33)
        self.assertEqual(stats['views']['paired']['change_checker']['both_correct'],0)
        self.assertEqual(stats['views']['single']['change_checker']['both_correct'],33)
        self.assertEqual(stats['paired_then_single']['both_correct'],33)
        self.assertEqual(stats['paired_then_single']['second_only_correct'],33)
        self.assertEqual(stats['all_four'],0)
        for bad in (rows[:-1],rows+[rows[0]],[dict(rows[0],reward=True)]+rows[1:]):
            with self.assertRaises(ValueError):
                panel.summarize(bad)
