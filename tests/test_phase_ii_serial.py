import json
import unittest
from research.phase_ii import swd,rffe,i2c,serial_review as sr
from task_families.i2c_sink_v1 import generate_v2,isolated


class SerialReview(unittest.TestCase):
    def test_single_fault_identity(self):
        for mode in ('byte','word'):
            original=generate_v2.rtl(mode,False)
            faults=isolated.controls(mode)
            for text in faults.values():
                self.assertEqual(text.count("16'h0080 ^ "),1)
                self.assertEqual(text.replace("16'h0080 ^ ",''),original)
            self.assertNotEqual(faults['reset_only'],faults['payload_only'])
            self.assertIn("item_data<=0;",faults['payload_only'])
            self.assertEqual(generate_v2.controls(mode)['data_bit_loss'].count("16'h0080 ^ "),2)

    def test_event_obligations(self):
        reads=list(swd.schedule())
        self.assertEqual(sum(r[3] for r in reads),6*36)
        self.assertEqual([row[4] for row in reads[63:68]],[1,0,0,1,0])
        self.assertEqual([v for _,_,due,v in i2c.schedule(True) if due][:2],[0x180,0xfe00])
        self.assertEqual(sum(x[2] for x in i2c.schedule(False)),23)
        for mode,start in [('rw',0),('w1c',255)]:
            rows=list(rffe.transactions(mode))
            self.assertEqual(rows[-16:],[('read',a,start) for a in range(16)])
            self.assertTrue(all(line.count('1')%2==1 for line in
                                (rffe.bits(i,8) for i in range(256))))
            self.assertEqual(rows[17][2],212 if mode=='rw' else 43)

    def test_binding_and_classification(self):
        report=sr.report()
        self.assertEqual((report['deliveries'],report['combined']),(36,318))
        self.assertEqual(report['status']['pass'],15)
        rows=list(map(json.loads,(sr.ROOT/'serial.jsonl').read_text().splitlines()))
        rows[0]['source']='substituted'
        with self.assertRaises(ValueError):
            sr.validate(rows)
