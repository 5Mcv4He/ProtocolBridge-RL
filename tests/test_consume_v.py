from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import consume, product
from research.phase_iv6.coverage import freeze


class JointReaderTests(unittest.TestCase):
    def test_restrictions_follow_merged_groups(self):
        def case(name,role,key='one',file='same'):
            return dict(trial=name,study_role=role,joint=key,source=file,phase='V',
                        reviewed=True,public_gap=False,reward=1,submitted=True,candidate=True)
        a,b = case('a','reserved'),case('b','standard')
        c,d = case('c','development'),case('d','development','two','other')
        rows = list(product.decisions([a,b,c,d],{}))
        self.assertFalse(rows[0]['positive_for_review'])
        self.assertFalse(rows[1]['positive_for_review'])
        self.assertTrue(rows[2]['positive_for_review'])
        self.assertFalse(rows[2]['outside_reserve'])
        self.assertFalse(rows[2]['outside_panels'])
        self.assertTrue(rows[3]['outside_panels'])
        with self.assertRaises(ValueError):
            list(product.decisions([a,dict(c,joint='disjoint')],{}))

    def test_changed_link_and_artifact(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            row = dict(trial='a',phase='V',joint='one',source='target')
            link = root/'eligibility.jsonl'
            files = dict(eligibility=freeze(link,[dict(row,outside_reserve=False)]),
                         ledger=freeze(root/'ledger.jsonl',[row]))
            pin = freeze(root/'summary.jsonl',[dict(files=files)])
            r, = consume.rows(root,pin,trial='a')
            self.assertFalse(r['eligibility']['outside_reserve'])
            link.write_text('{}\n')
            with self.assertRaises(ValueError):
                list(consume.rows(root,pin))
            with self.assertRaises(ValueError):
                list(consume.rows(root,'f'*64))

    def test_authenticate_before_extraction(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'records.jsonl'
            pin = freeze(path,[dict(condition='control')])
            path.write_text('{"condition":"treatment"}\n')
            with self.assertRaises(ValueError):
                list(consume.authenticated(path,pin))
