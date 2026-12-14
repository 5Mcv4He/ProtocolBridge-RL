import tempfile
import unittest
from pathlib import Path

from task_families.ahb_router_v1.campaign import conditions, materialize
from task_families.ahb_router_v1.contract import mapped, validate
from task_families.ahb_router_v1.generate import generate
from task_families.ahb_router_v1.materials import input_rows


class RoutedConversion(unittest.TestCase):
    def setUp(self):
        self.c = dict(task_id='a2pr_edges_v1', windows=[[0x1040, 16], [0x1004, 20]],
                      transfer_bytes=[1, 2, 4], delivery='rtl_implementation')

    def test_finite_topology(self):
        for windows in ([[0, 16]], [[0, 20], [16, 16]], [[4, 16], [65536, 16]],
                        [[True, 16], [32, 16]], [[0xfffffff4, 16], [0xffffff00, 16]]):
            with self.assertRaises(ValueError):
                validate(dict(self.c, windows=windows))

    def test_target_identity_and_local_lanes(self):
        for address, size, target, offset, mask in (
                (0x1004, 4, 1, 0, 15), (0x1016, 2, 1, 16, 12),
                (0x1018, 1, -1, 0, 0), (0x104f, 1, 0, 12, 8),
                (0x1041, 2, -1, 0, 0), (0x1050, 4, -1, 0, 0)):
            self.assertEqual(mapped(self.c, address, size, True),
                             dict(target=target, local_address=offset, strobe=mask, error=int(target<0)))

    def test_distinct_storage_and_error_no_update(self):
        for target in range(2):
            rows = input_rows(self.c, target)
            self.assertEqual([x['target'] for x in rows[:2]], [target]*2)
            self.assertEqual(rows[0]['data'], rows[1]['read_data'])
            self.assertEqual(rows[10]['data'], rows[12]['read_data'])
            self.assertNotEqual(rows[11]['data'], rows[12]['read_data'])
            self.assertEqual([x['read_data'] for x in rows[-2:]], [0x10203041, 0x102165ba])

    def test_word_only_adjacent_top(self):
        c = dict(self.c, windows=[[0xffffffd0, 16], [0xffffffe0, 16], [0xfffffff0, 16]],
                 transfer_bytes=[4])
        self.assertEqual(mapped(c, 0xfffffffc, 4, False)['target'], 2)
        self.assertEqual(mapped(c, 0xfffffffe, 2, False)['target'], -1)
        with tempfile.TemporaryDirectory() as tmp:
            m = generate(c, Path(tmp)/'package')
            self.assertFalse({5,6} & {x['fault'] for x in m['controls']})
            self.assertEqual(set(conditions(m['controls'][0], 3)),
                             {(0,0,0),(0,1,0)} | {(phase,0,i) for phase in (1,2,3) for i in range(3)})

    def test_changed_vectors_rejected_before_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'p'
            generate(self.c, p)
            (p/'inputs/target-0.txt').write_text('')
            with self.assertRaises(ValueError):
                materialize(p, Path(tmp)/'bank')
