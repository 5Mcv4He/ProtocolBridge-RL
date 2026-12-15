import unittest
from unittest.mock import patch

from environment.ahb_backend_v1 import ROOT, read
from environment.task_pool_v12 import REVIEW, query
from verification_components.ahb_source_v2 import source_policy, lexical_policy


class RegroupedInterface(unittest.TestCase):
    def test_actual_submission(self):
        source = (ROOT/read(REVIEW)['source']).read_text()
        self.assertEqual(lexical_policy(source), 'fixed_interface')
        self.assertIsNone(source_policy(source))
        for old, new in [('input logic clk', 'output logic clk'),
                         ('input logic clk', 'input logic signed clk'),
                         ('[1:0] htrans', '[2:0] htrans'),
                         ('input logic rst_n', 'input logic clk'),
                         ('endmodule', 'initial $finish; endmodule')]:
            self.assertIn(old, source)
            self.assertIsNotNone(source_policy(source.replace(old, new)))

    def test_hold(self):
        rows = [dict(domain=d) for d in ('ahb_to_apb_v1', 'ahb_to_apb_banked_v1', 'ahb_router_v1')]
        with patch('environment.task_pool_v12.prior', return_value=dict(
                tasks=rows, withheld=[{'task_id':'previous'}], source_matched_count=4)):
            p = query(None)
            self.assertEqual(p['tasks'], rows[-1:])
            self.assertEqual(len(p['withheld']),3)
