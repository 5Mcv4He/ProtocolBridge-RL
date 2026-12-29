import os
import unittest
from unittest.mock import patch

from research.phase_viii import challenge as c, tasks


class Supplemental(unittest.TestCase):
    def test_payload_commands(self):
        for b in (0, 255):
            commands = {word >> 8 for rst,word in c.EVENTS if not rst and word & 255 == b}
            self.assertEqual(len(commands), 256)

    def test_unsupported_rule_is_not_measured(self):
        rule = ('a', 'b', 'c && d')
        with patch.object(c, '_table', side_effect=AssertionError):
            for expr in ('state && a', 'b[0]', 'a ? b : (c + d)'):
                self.assertEqual(c._check(rule, expr, None)['status'], 'unknown')

    def test_lost_trace(self):
        t = tasks.cases('dev')[0]
        missing = ValueError('Incomplete or unknown measurement')
        with patch.object(c, '_trace', side_effect=[missing, c._truth('dev', t['obj'], t['version'])]):
            result = c.confirm('dev', t, t['good'])
            self.assertEqual(result['status'], 'unknown')
            self.assertEqual(result['reason'], 'unmeasured_pins')
        with patch.object(c, '_trace', side_effect=[missing, ()]):
            with self.assertRaisesRegex(ValueError, 'Failed supplemental reference'):
                c.confirm('dev', t, t['good'])

    def test_outside_scope(self):
        t = tasks.cases('dev')[0]
        source = t['good'].replace('stamp<=0', 'stamp<=1')
        self.assertEqual(c.confirm('dev', t, source)['status'], 'unknown')

    @unittest.skipUnless(os.environ.get('IV'), 'Needs Icarus')
    def test_controls(self):
        rows = c.audit()['rows']
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r['full_scope'] and not r['v1_pin_errors'] for r in rows))
        self.assertEqual(sum(not r['edit_scope'] for r in rows), 1)
        bad, = (r['supplemental'] for r in rows if r['kind'] == 'payload')
        self.assertEqual(bad['first'], dict(edge=2, event=[0,2048], expected=32768, actual=0))
        for r in rows:
            if r['kind'] == 'masked':
                self.assertEqual(r['supplemental']['mismatches'], 0)
                self.assertNotEqual(r['diagnostic']['expected'], r['diagnostic']['actual'])

    @unittest.skipUnless(os.environ.get('IV'), 'Needs Icarus')
    def test_local_error(self):
        rule = ('a', 'b', 'c && d')
        result = c._check(rule, 'a ? b : (c || d)', os.environ['IV'])
        self.assertEqual(result['status'], 'contradicted')
        self.assertEqual(len(result['mismatches']), 4)
