import unittest
from itertools import product

from task_families.event_supervision import design as d,score as s


class TestEvent(unittest.TestCase):
    def test_expiry(self):
        for mode,late in [('trip',1),('restart',0)]:
            c = d.Supervisor(d.WATCH,mode+'_set',False)
            self.assertEqual(len(s.access(c)),10)
            tick = (0,1,1,0,0,0)
            seq = [s.RESET]+[tick]*4+[(0,1,1,1,1,1),tick]
            out = list(s.predict(c,seq))
            self.assertEqual(out[-2],(1,late,0,0))
            self.assertEqual(out[-1],(0,0,late,late))

    def test_edges(self):
        for mode,fall in [('both',1),('rise',0)]:
            for priority,latch in [('set',1),('clear',0)]:
                c = d.Supervisor(d.CAPTURE,mode+'_'+priority,True)
                self.assertEqual(len(s.access(c)),12)
                high = (0,1,1,1,0,0)
                low = (0,1,1,0,0,0)
                seq = [s.RESET,high,high,low,high,high,(0,1,0,0,0,0),
                       (0,1,1,1,1,1),low,low,low,(0,0,1,1,0,0)]
                out = list(s.predict(c,seq))
                self.assertFalse(any(any(x) for x in out[:7]))
                self.assertEqual(out[7:9],[(0,1,0,0),(1,0,latch,latch)])
                self.assertEqual(out[-2],(1,fall,latch,latch))
                self.assertFalse(any(out[-1]))

    def test_reachability(self):
        traces = set()
        for c in d.objects():
            seen = set()
            state = s.initial(c)
            stream = list(s.drivers(c,'terminal'))
            for row in stream:
                seen.add((state,row))
                state,_ = s.step(c,state,row)
            self.assertEqual(seen,set(product(s.access(c),s.ALPHABET)))
            if not c.observer:
                common = list(s.drivers(d.Supervisor(c.family,c.mode,False),'heldout'))
                traces.add((c.family,tuple(s.predict(c,common))))
        self.assertEqual(len(traces),8)
