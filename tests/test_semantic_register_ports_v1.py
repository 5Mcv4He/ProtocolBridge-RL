import unittest
from unittest.mock import patch
from task_families.apb_register_v1.generate import PORTS
from verification_components.rtl_interface_v1.ports import ports,compare,UnsupportedHeader
from verification_components.register_source_v3.policy import source_policy
from verification_components.register_source_v3.campaign import grade

class SemanticPorts(unittest.TestCase):
    def test_independent_expected_interface(self):
        module, actual = ports(PORTS)
        expected = [('clk','input',None),('rst_n','input',None),('psel','input',None),
            ('penable','input',None),('pwrite','input',None),('paddr','input',(31,0)),
            ('pwdata','input',(31,0)),('pstrb','input',(3,0)),('prdata','output',(31,0)),
            ('pready','output',None),('pslverr','output',None)]
        self.assertEqual(module, 'bridge')
        self.assertEqual([(p['name'],p['direction'],p['bounds']) for p in actual], expected)
        self.assertTrue(all(p['signed'] is False for p in actual))
    def test_repeated_direction_and_optional_wire_grouping(self):
        for header in [PORTS,PORTS.replace('pready,pslverr','pready, output logic pslverr'),PORTS.replace('logic','wire'),PORTS.replace('logic',''),PORTS.replace('logic','logic unsigned')]:
            self.assertIsNone(source_policy(header+'endmodule'))
    def test_comment_is_space_not_identifier_join(self):
        self.assertIsNone(source_policy(PORTS.replace('pready,','pready /* a */ ,')+'endmodule'))
        self.assertIsNotNone(source_policy(PORTS.replace('pready','pre/* a */ady')+'endmodule'))
    def test_new_direction_resets_range(self):
        _,p=ports('module m(input [31:0] a,b, output c,d);')
        self.assertEqual([x['bounds'] for x in p],[(31,0),(31,0),None,None])
    def test_wrong_direction_width_name_order_signed_or_duplicate_rejected(self):
        variants=[PORTS.replace('output logic pready','input logic pready'),PORTS.replace('[31:0] paddr','[30:0] paddr'),PORTS.replace('pslverr','wrong'),PORTS.replace('pready,pslverr','pslverr,pready'),PORTS.replace('logic [31:0] paddr','logic signed [31:0] paddr'),PORTS.replace('pready,pslverr','pready,pready'),PORTS.replace('[31:0] paddr','[0:31] paddr')]
        for h in variants:self.assertIsNotNone(source_policy(h+'endmodule'),h)
    def test_unsupported_syntax_is_explicit_not_guessed(self):
        for h in ['module bridge(a);','module bridge #(parameter W=32)(input [W-1:0] a);','module bridge(input [31:0][1:0] a);','module bridge(input logic a=0);','module bridge(input foo a);']:
            self.assertIsNotNone(source_policy(h+'endmodule'))
    def test_prior_security_rejections_retained(self):
        for body in ['initial begin end','$display(1);','bind x y z();','assign a=dut.x;','`include "x"','module other;endmodule','interface hidden;endinterface']:
            self.assertIsNotNone(source_policy(PORTS+body+'endmodule'))
    def test_interface_acceptance_never_claims_functionality(self):
        self.assertIsNone(source_policy(PORTS+'assign pready=0;endmodule'))
    def test_source_rejection_before_functional_tool(self):
        import tempfile,json
        from pathlib import Path
        c=dict(task_id='apb_register_guard_test_v1',wait_cycles=0,registers=[dict(address=0,reset=0,write_mask=0xffffffff,access='rw'),dict(address=4,reset=1,write_mask=0,access='ro')])
        with tempfile.TemporaryDirectory() as tmp,patch('verification_components.register_source_v3.campaign.functional_grade') as tool:
            p=Path(tmp);s=p/'candidate.sv';s.write_text(PORTS.replace('pslverr','wrong')+'endmodule')
            r=grade(c,s,p/'grade',p/'absent-config');self.assertIsNone(r['reward']);self.assertEqual(r['category'],'invalid_submission');tool.assert_not_called()
