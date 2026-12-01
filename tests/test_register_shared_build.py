import json
import tempfile
import unittest
from pathlib import Path
from task_families.apb_register_v1.generate import generate
from task_families.apb_register_bank_v1.materialize import materialize

class SharedBuildTests(unittest.TestCase):
    def contract(self,name,wait=0):
        return dict(task_id='apb_register_'+name+'_v1',wait_cycles=wait,registers=[dict(address=4,reset=1,write_mask=0xffffffff,access='rw'),dict(address=16,reset=2,write_mask=0,access='ro')])

    def test_identity_and_checker_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);generate(self.contract('one'),p/'a');generate(self.contract('two',2),p/'b')
            m=materialize([p/'a',p/'b'],p/'bank')
            self.assertEqual(len(m['rows']),15)
            self.assertEqual({r['task_id'] for r in m['rows']},{'apb_register_one_v1','apb_register_two_v1'})
            original=Path('task_families/apb_register_v1/tb.sv.in').read_text()
            self.assertEqual((p/'bank/tb.sv').read_text(),original.replace('[REG_COUNT]','[4]'))
            self.assertIn('selection>=15',(p/'bank/candidate.sv').read_text())
            self.assertFalse(m['admitted'])

    def test_duplicate_rejected_before_materialization(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);generate(self.contract('one'),p/'a')
            with self.assertRaises(ValueError):materialize([p/'a',p/'a'],p/'bank')
            self.assertFalse((p/'bank').exists())

    def test_changed_control_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);generate(self.contract('one'),p/'a')
            (p/'a/fixtures/reference.sv').write_text('module bridge();endmodule')
            with self.assertRaises(ValueError):materialize([p/'a'],p/'bank')
            self.assertFalse((p/'bank').exists())

if __name__=='__main__':unittest.main()
