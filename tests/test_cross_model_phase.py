import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from research.bridge_phase.checker import Grader, compile_table, independent, explore
from research.bridge_phase.generate import controls, development
from research.bridge_phase.session import acceptance


class ReadPhase(unittest.TestCase):
    def test_rejection_and_activation(self):
        artifact=acceptance(27)
        self.assertEqual(len(artifact['scripted']),3)
        self.assertEqual(artifact['model_starts'],0)
        self.assertEqual({k for k,v in artifact['controls'].items() if v['capture_only']!=v['public']},
                         {'ready_withdrawn','discard_overlap','reset_leak'})
        self.assertEqual({k for k,v in artifact['controls'].items() if v['terminal']},{'legal','ledger'})

    def test_reset_and_replacement(self):
        started=['111001','110101']
        self.assertIsNone(independent(started+['110110','111111','110100']))
        self.assertEqual(independent(started+['111111','101000']),3)
        self.assertIsNone(independent(started+['011111','101000']))
        self.assertEqual(independent(started+['011111','101111']),3)

    def test_table_restrictions(self):
        for raw in (b'{"0":[],"0":[]}',b'{"0":[["......","0"]]}',b'{"1":[]}',
                    b'{"0":[["------","2"]]}',b'{"0":[["------",1]]}',b' '*8193):
            with self.subTest(raw=raw[:30]), self.assertRaises(ValueError):
                compile_table(raw)

    def test_error_after_many_waits(self):
        # Deliberately fail only after a string of wait cycles.
        table=controls()['legal']
        for i in (3,4,5):
            table[str(i)]=[rule[:] for rule in table['2']]
            table[str(i-1)][1]=['1-0110',str(i)]
        table['5'][1]=['1-0110','!']
        stats,paths=explore(compile_table(json.dumps(table).encode()))
        self.assertTrue(stats['false_alarms'])
        self.assertEqual(len(paths['false_alarms']),6)
        self.assertIsNone(independent(paths['false_alarms']))

    def test_no_reserved_fallback(self):
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'checker.json'
            src.write_text(json.dumps(controls()['legal']))
            with self.assertRaises(ValueError):
                Grader(development()).grade(src,Path(tmp)/'heldout','heldout')
