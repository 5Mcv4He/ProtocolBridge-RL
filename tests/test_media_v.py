import unittest
from itertools import combinations
from task_families.framed_capture import design,score
from research.phase_v import bundle,media


class Framing(unittest.TestCase):
    def test_distinguishable_on_common_stimuli(self):
        for family in (design.AUDIO,design.VIDEO):
            variants = [p for p in design.objects() if p.family==family and not p.observer]
            self.assertEqual(len(variants),8)
            for role in ('public','terminal'):
                for p in variants:
                    seq = list(score.drivers(p,*score.STAGES[role]))
                    traces = {tuple(score.predict(q,seq)) for q in variants}
                    self.assertEqual(len(traces),len(variants))

    def test_bundle(self):
        log = 'PROBE 1 DIFF 3 pins 0 1\nPROBE 0 COMPLETE 10\nCOMPLETE 10'
        self.assertEqual(bundle.parse(log,2,10)[1]['index'],3)
        for broken in (log.split('\n',1)[1],log+'\nPROBE 0 COMPLETE 10',log[:-1]):
            with self.assertRaises(ValueError):
                bundle.parse(broken,2,10)

    def test_mailbox(self):
        c = design.Receiver(design.AUDIO,'direct_drop_loss',False)
        seq = [(1,0,0,0,0,0)]
        for word in (0x1122,0x4365,0x8989):
            seq += [(0,1,int(i>=8),(word>>(15-i))&1,int(word==0x8989 and i==15),
                     int(word==0x4365 and i==15)) for i in range(16)]
        seq.append((0,0,0,0,0,0))
        out = list(score.predict(c,seq))
        self.assertEqual(out[-3:],[(1,1,0x1122,0),(1,1,0x1122,1),(1,1,0x8989,0)])
