import copy
import json
import tempfile
import unittest
from pathlib import Path
from task_families.ahb_to_apb_v1.generate import generate
from task_families.ahb_to_apb_v1.grade_inputs import derive, vector_text
from task_families.ahb_to_apb_v1.grade_tb import render
from task_families.ahb_to_apb_v1.instance_controls import build

C = dict(task_id='a2p_bank_grade_v1', base=0x100c, size=4100,
         transfer_bytes=[1,2,4], delivery='rtl_implementation')


class IndependentControls(unittest.TestCase):
    def test_closed_bank_uses_same_checker_and_inputs_and_complete_fault_set(self):
        for sizes in ([1,2,4], [4]):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp); c=dict(C, transfer_bytes=sizes)
                generate(c, root/'candidate'); value=derive(c, dict(public=1,terminal=2,heldout=3))['public']
                bank=build(root/'candidate', value, root/'bank')
                self.assertEqual((root/'bank/tb.sv').read_text(), render(len(value['vectors'])))
                self.assertEqual((root/'bank/vectors.txt').read_text(), vector_text(value))
                expected=set(range(12)) - ({2,6} if sizes==[4] else set())
                self.assertEqual({r['fault'] for r in bank['rows']}, expected)
                self.assertEqual(sum(r['positive'] for r in bank['rows']), 2)

    def test_manifest_omission_and_input_mutation_rejected_before_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); generate(C, root/'candidate')
            value=derive(C, dict(public=1,terminal=2,heldout=3))['public']
            changed=copy.deepcopy(value); changed['vectors'][0]['wait_cycles']=8
            with self.assertRaises(ValueError): build(root/'candidate', changed, root/'rejected')
            self.assertFalse((root/'rejected').exists())
            p=root/'candidate/manifest.json'; m=json.loads(p.read_text()); del m['files']['spec.md']; p.write_text(json.dumps(m))
            with self.assertRaises(ValueError): build(root/'candidate', value, root/'rejected')
            self.assertFalse((root/'rejected').exists())
