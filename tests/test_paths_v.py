import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_v.channels import PATHS
from task_families.transaction_paths import score, design


class PathsTest(unittest.TestCase):
    def test_order_and_flush(self):
        for mode in ('stored','fallthrough'):
            c = design.Contract('queue',mode,False)
            seq = [(1,0,1,1,55)] + [(0,0,1,int(i>=3),i) for i in range(13)]
            seq += [(0,1,1,1,50),(0,0,1,1,99),(0,0,0,1,0)]
            out = list(score.predict(c,seq))
            self.assertEqual(out[4:14],[(1,1,i,3) for i in range(10)])
            self.assertEqual(out[-3],(0,0,0,0))
            self.assertEqual(out[-2:],[(1,1,99,0),(0,0,0,0)] if mode=='fallthrough'
                             else [(1,0,0,0),(0,1,99,1)])

    def test_issue_ownership(self):
        for mode in ('priority','rotate'):
            c = design.Contract('router_ownership',mode,False)
            seq = [(1,3,1,2,1,1,8,3),(0,3,5,6,1,1,1,3),
                   (0,3,7,8,1,1,2,2),(0,0,2,3,0,1,3,1),(0,0,3,4,0,1,4,3)]
            out = list(score.predict(c,seq))
            bit,tag = (2,8) if mode=='rotate' else (1,7)
            self.assertEqual(out,[(0,)*6,(1,0,0,0,0,0),(bit,1,5,2,0,1),
                                  (0,1,5,3,1,2),(0,bit,tag,4,1,1)])

    def test_gate(self):
        data = list(PATHS.catalog())
        self.assertEqual(len({i['config'] for i,s,p in data}),40)
        with TemporaryDirectory() as root:
            slot = data[0][1]
            _,files,g,review = PATHS.bind(slot,Path(root)/'ok')
            self.assertIs(review,type(g).replay)
            self.assertEqual(g.policy(files['target.sv'].read_text()),None)
            self.assertEqual(g.policy(g.c.header+'initial $finish; endmodule'),'construct')
            with self.assertRaises(ValueError):
                PATHS.bind(dict(slot,feedback='leak'),Path(root)/'bad')
