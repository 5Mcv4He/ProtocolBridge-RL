import unittest
from tempfile import TemporaryDirectory
from shutil import copytree
from pathlib import Path
from research.cross_model_lineage import HOME, combine, read, review
from research.cross_model_followup import rebuild
from research.cross_model_extension import qualify

ROOT = HOME/'paired-study'


class DerivationTests(unittest.TestCase):
    def test_join(self):
        index = review(9)
        self.assertEqual(index, read(ROOT/'lineage-0009.json'))
        self.assertEqual(index['by_branch']['append']['public_retest_chain_candidate'],1)
        self.assertEqual(index['by_branch']['phase']['binary'],2)
        self.assertEqual(index['by_branch']['phase']['interruption_review_only'],1)
        self.assertEqual(len(index['rows']),19)
        self.assertEqual(len({r['origin']['file'] for r in index['rows'] if r['branch']=='append'}),2)

    def test_group_integrity(self):
        rows = read(ROOT/'lineage-0009.json')['rows']
        with self.assertRaisesRegex(ValueError,'Repeated trial'):
            combine(rows+rows[:1])
        rows[-1]['keep_together']='separate'
        with self.assertRaisesRegex(ValueError,'Split parent'):
            combine(rows)

    def test_receipt(self):
        controls = read(ROOT/'derived/append-controls.json')
        info = {'source':controls[0]['origin']}
        for key, value in [('compile_exit',1),('simulation_exit',124),('distinct_signatures',6)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                qualify([dict(r,**{key:value}) if r['role']=='terminal' and r['arm']=='negative'
                         else r for r in controls],info)
        with self.assertRaises(ValueError):
            qualify(controls[1:],info)

    def test_control_and_stop_tampering(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bank = root/'phase-controls.json'
            copytree(ROOT/'derived',root/'derived')
            bank.write_text('{}')
            with self.assertRaisesRegex(ValueError,'Changed control bank'):
                rebuild(root/'derived')
            bank.write_bytes((ROOT/bank.name).read_bytes())
            stop, = (root/'derived/interruptions').glob('*.json')
            import json
            stop.write_text(json.dumps(dict(read(stop),reward=0)))
            with self.assertRaisesRegex(ValueError,'Invalid interruption'):
                rebuild(root/'derived')
