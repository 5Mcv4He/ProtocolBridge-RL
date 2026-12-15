import tempfile
from pathlib import Path
import unittest

from scripts.legacy_score_v1 import HOME, read
from task_families.legacy_repair_v1.source import SITES, allowed, fixture
from task_families.serial_assertions_v1.property import parse as strict
from task_families.serial_assertions_v1.gate import qualify
from task_families.serial_assertions_v2.grouping import parse as grouped
from verification_resources.spmi_capture_v1.decode import decode


class History(unittest.TestCase):
    def test_repair_scope(self):
        for k, (marker, *_) in SITES.items():
            start = fixture(k)
            self.assertTrue(allowed(k, start.encode()))
            self.assertTrue(allowed(k, fixture('reference').encode()))
            self.assertFalse(allowed(k, start.replace(marker,'').encode()))
            self.assertFalse(allowed(k, start.replace(marker,'pstrb <= strb_buf; $finish;').encode()))
            self.assertFalse(allowed(k, start.replace('!ah','ah').encode()))
        self.assertFalse(allowed('bad_strobe',fixture('bad_reset_response').encode()))

    def test_frozen_outcomes(self):
        checks = read(HOME/'legacy-control.json')['checks']
        self.assertEqual(checks['reference']['checked']+checks['reference']['aborted'],2868)
        self.assertEqual(checks['reference']['cross'],576)
        self.assertEqual(checks['bad_strobe']['category'],'transaction_functional_error')
        self.assertEqual(checks['bad_reset_response']['category'],'protocol_timing_error')


class PinChallenge(unittest.TestCase):
    def test_payload_and_framing(self):
        # Synthetic one-byte write. Validate count, odd parity, both monitors
        # and exact edge indexing. This is a parser test, not a VIP run.
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            line='| 1 | 40 |{}|x0|EXTENDED_REGISTER_WRITE|x2|0|1|x0(x), x1(0)|1|{}|'
            for role,device in [('TX','master'),('RX','slave')]:
                (root/(device+'_0.transaction_trace')).write_text(line.format(role,"'h83"))
            bits='0010000000000'+'000000010'+'100000110'+'010'
            log=root/'simulation.log'
            def write(stream):
                log.write_text('UVM_ERROR :    0\nUVM_FATAL :    0\n'+
                    ''.join(f'PB_DOWN {i} {value}\n' for i,value in enumerate(stream,1)))
            write(bits)
            self.assertEqual(decode(root),[[(23,131,0)]])
            for bad in (bits[:-1], bits[:-4]+'1010', bits[:20]+'z'+bits[21:],
                        bits[:22]+'010000110'+bits[-3:]):
                write(bad)
                with self.assertRaises(ValueError):
                    decode(root)
            write(bits)
            (root/'slave_0.transaction_trace').write_text(line.format('RX',"'h84"))
            with self.assertRaises(ValueError):
                decode(root)


class AssertionScope(unittest.TestCase):
    def test_syntax_only(self):
        for raw in (b'valid |-> ((^data) == parity)', b'((valid)) |-> ((^data) != (parity))'):
            with self.assertRaises(ValueError):
                strict(raw)
            self.assertEqual(grouped(raw).operator,'|->')
        for raw in (b'valid|->!^data', b'valid |-> (^data == (valid || parity))',
                    b'valid |-> (parity; endmodule)', b'valid |=> (reset |-> valid)',
                    b'((valid) |-> ((^data))', b'valid |-> (parity) || (1\'b0))'):
            with self.assertRaises(ValueError):
                grouped(raw)

    def test_signal_gates(self):
        for kind in ('even','odd','pulse'):
            plan = read(HOME/(kind+'-gate-plan.json'))
            jobs = read(HOME/(kind+'-gate.json'))['jobs']
            qualify(plan,jobs)
            for key,wrong in [('actual_hits',0),('false_alarms',1),('missed',1),('compile_exit',1)]:
                with self.assertRaises(ValueError):
                    qualify(plan,[dict(jobs[0],**{key:wrong}),*jobs[1:]])
