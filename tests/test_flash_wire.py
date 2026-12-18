from unittest import TestCase
from research.phase_iv import flash_wire as w


class Discovery(TestCase):
    def test_control(self):
        body = b'ONFI'+bytes(range(250))
        page = body+w.checksum(body).to_bytes(2,'little')
        self.assertFalse(w.valid(body))
        self.assertTrue(w.valid(page))
        self.assertEqual(w.challenges(page),dict(single=2048,collision_accepted=True,
                                                wrong_identifier_rejected=True))

    def test_binding(self):
        records = w.json.loads((w.ROOT/'flash.json').read_text())
        self.assertEqual(w.audit(records)['active'],2)
        records[0]['verdict'] = 'valid_discovery'
        with self.assertRaises(ValueError):
            w.audit(records)
        with self.assertRaises(ValueError):
            w.decode('SvtTestEpilog:            Passed\nUVM_FATAL : 0\nUVM_ERROR : 0\n','combined')
