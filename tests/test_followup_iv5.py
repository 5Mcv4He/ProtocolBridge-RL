from collections import Counter
import unittest

from research.phase_iv5 import consumer, effects, joint, missing, refresh, trailer
from research.phase_iv5.matched import v


class FollowupTests(unittest.TestCase):
    def test_condition_recovery(self):
        originals = missing.originals()
        self.assertEqual(len(originals),29)
        starts = list(missing.panel())
        self.assertEqual(len({s['trial'] for s in starts}),58)
        for s in starts:
            profile,old = originals[s['reference']]
            self.assertEqual(profile,s['profile'])
            for k in ('initial','task','spec','feedback','verifier'):
                self.assertEqual(s[k],old[k])
            factor = 2 if s['test_policy']=='half' else 1
            self.assertEqual(s['limits']['tests']*factor,old['limits']['tests'])

    def test_repeat_pairs(self):
        selected = v.read(refresh.SOURCE)
        self.assertEqual(len({b['task'] for b in selected['blocks']}),24)
        self.assertEqual(set(Counter(b['profile'] for b in selected['blocks']).values()),{4})
        self.assertLessEqual(selected['forecast'],selected['budget'])
        items = list(consumer.read('repeat',set()))
        self.assertEqual(len(items),192)
        stats = effects.contrast('repeat',items)
        self.assertEqual(stats['blocks'],24)
        self.assertEqual(stats['direction'],dict(improved=7,same=12,worse=5))
        with self.assertRaises(ValueError):
            effects.contrast('repeat',items[1:])

    def test_repair_binding(self):
        starts = list(trailer.catalog())
        self.assertEqual(len(starts),6)
        self.assertEqual(len({r['initial'] for r,*_ in starts}),6)
        evidence = v.read(trailer.GATE)
        self.assertEqual(sum(r['base']=='pass' and r['reward']==0 for r in evidence),2)
        self.assertEqual(sum(r['reward']==1 for r in evidence),36)
        industrial = v.read(trailer.ROOT/'tail-vcs.json')
        self.assertEqual(len(industrial),36)
        for s,_,_,_ in starts:
            counterexamples = [r for r in industrial if r['task']==s['parent']
                               and r['status']=='counterexample']
            self.assertEqual(len(counterexamples),1)
            self.assertEqual(counterexamples[0]['source'],s['initial'])

    def test_reserved_excluded(self):
        r,d = next(consumer.read('pilot',set()))
        row,binding = joint.material('reserve',r,d)
        self.assertFalse(row['candidate'])
        self.assertFalse(binding[1]['candidate'])
        row['joint'] = binding[0]['keep_together']
        self.assertEqual(next(joint.gaps([row]))['action'],'exclude')
