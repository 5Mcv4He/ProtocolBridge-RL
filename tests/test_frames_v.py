from itertools import product
import unittest

from task_families.frame_commit import design as d, score
from research.phase_v.frames_entry import FRAMES


class Frames(unittest.TestCase):
    def test_exhaustive_end_around_and_identifier(self):
        self.assertEqual(score.protected(18),146)
        for h,x,y in product((0,146),range(256),range(256)):
            s = h+x+y
            self.assertEqual(score.checksum([h,x,y]),255-((s-1)%255+1 if s else 0))

    def test_separate_profiles_and_observe_conflicts(self):
        for role,params in score.STAGES.items():
            outcomes = {d.SPMI:set(),d.LIN:set()}
            for p in d.objects():
                if p.observer:
                    continue
                seq = [row for q in d.objects() if q.family==p.family and not q.observer
                       for row in score.drivers(q,*params)]
                rows = list(score.predict(p,seq))
                outcomes[p.family].add(tuple(rows))
                self.assertTrue(any(r[2] for r in rows))
                self.assertTrue(any(r[3] for r in rows))
                self.assertTrue(any(r[1] for r in rows))
                for event,r in zip(seq,rows,strict=True):
                    self.assertLessEqual(sum(r[1:4]),1)
                    if event[0]:
                        self.assertFalse(any(r))
                    if event[1] or event[3] or not event[5]:
                        self.assertFalse(any(r[1:4]))
            self.assertEqual([len(a) for a in outcomes.values()],[4,4])

    def test_admission(self):
        rows = list(FRAMES.catalog())
        self.assertEqual(len(set(i['config'] for i,s,p in rows)),80)
        self.assertEqual(len(set(s['spec'] for i,s,p in rows)),16)
