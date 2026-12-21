import unittest
from research.phase_v.bridges import design,Grade
from task_families.bridge_lifetimes.score import predict,transfer
from task_families.event_properties import verify
from research.phase_v.property_gate import controls


class BridgeChecks(unittest.TestCase):
    def test_ahb_error_and_back_to_back(self):
        c = design.Bridge(design.AHB,'byte',False)
        req = (0,1,0x37,1,44,0,3,3)
        rd = (0,1,0x05,0,15,0x9876,1,0)
        wait = (0,1,0x10,1,99,0x9999,2,3)
        seq = [(1,)+req[1:],req,rd,req,wait,req,req,rd,wait,wait,rd,req]
        out = list(predict(c,seq))
        self.assertEqual(out[2],(0,)*9)
        self.assertEqual(out[3][3:],(1,0,0x34,1,8,15))
        self.assertEqual(out[4:6],[(0,0,0,1,1,0x34,1,8,15)]*2)
        self.assertEqual([r[:3] for r in out[6:8]],[(0,1,0),(1,1,0)])
        self.assertEqual(out[9][3:],(1,0,4,0,0,0))
        self.assertEqual(out[11][:3],(1,0,0x9876))

    def test_half_request_reset(self):
        c = design.Bridge(design.ROUTE,'stripe',False)
        aw = (0,1,0x8f,0,111,3,1,1,0)
        w = (0,0,0x01,1,222,9,0,1,3)
        reset = (1,)+w[1:]
        out = list(predict(c,[reset,aw,reset,w,aw,w,w,w]))
        self.assertEqual(out[4][:2],(1,0))
        self.assertEqual(out[5][4:],(2,0,0x47,1,9,222))
        self.assertEqual(out[6:],[(0,0,0,0,2,1,0x47,1,9,222)]*2)

    def test_swapped_strobes(self):
        self.assertEqual(transfer('swap',0x12,0x87654321,11,1),(1,0x12,1,13,0x21436587))
        for p in design.objects():
            self.assertIsNone(Grade(p).policy(p.source('onehot')))

    def test_property_exhaustive(self):
        for obj in verify.contracts.objects():
            for info,r in controls(obj):
                self.assertEqual(info['delta']['pairs'],256)
                self.assertEqual(verify.parse(obj,r.render().encode()),r)
            for x in [b'',b'rst |-> rst',b"1'b1 |=> 1'b1; // extra",b'! |-> ack',b'ack |-> ack |-> ack']:
                with self.assertRaises(ValueError):
                    verify.parse(obj,x)

    def test_shared_build(self):
        from research.phase_v import bundle,services
        from research.phase_v.calibration import DATA
        bundle.audit(services.GATE,DATA/'services-open.jsonl',DATA/'services-packed.jsonl')
