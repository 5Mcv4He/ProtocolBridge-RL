import unittest

from research.phase_ii import probes as p


class DiagnosticReplay(unittest.TestCase):
    def test_frozen_submissions_and_minima(self):
        summary = p.summary()
        self.assertEqual(summary['tasks'],48)
        self.assertEqual(summary['terminal'],
                         {'pass':172,'invalid':11,'length':27,'behavior':71})
        self.assertEqual(summary['public'],{'pass':167,'invalid':114,'length':113,'behavior':393})
        self.assertFalse(summary['discrepancies'])
        self.assertEqual(len(summary['reduction']),27)
        impossible, = [z for z in summary['reduction'] if not z['hits']]
        self.assertEqual(impossible,dict(trial='qwen-f1164efc9df56a7ba16f-03',
                                         start=12,minimum=7,legal=56,hits=0))

    def test_disjoint(self):
        rows = p.load()[0]
        scored = {r['trial'] for r in rows if r['submitted']}
        groups = []
        for suite in ('challenges','credit','serial'):
            path = p.STUDY.parents[1]/'phase-ii'/(suite+'.jsonl')
            groups.append({p.json.loads(z)['case'] for z in path.read_text().splitlines()} & scored)
        groups.append({z['trial'] for z in p.review()})
        combined = set.union(*groups)
        self.assertEqual(len(combined),sum(map(len,groups)))
        self.assertEqual(len(combined),616)
        self.assertEqual(sum(r['reward']==1 for r in rows if r['trial'] in combined),371)

    def test_channels(self):
        self.assertEqual(list(p.bridge(8,'legal',[(9,1),(10,2)])),[(0,(1,)),(0,(2,3))])
        self.assertEqual(next(p.bridge(8,'Send the aligned',[(9,1)])),(8,(1,)))
        bank = {0:('w1c',0xffff,0x1234)}
        encode = lambda word:int(word[::-1],2)
        rows = [(0,1,0xffff),(0,2,0xffff)]
        self.assertEqual(list(map(encode,p.register(bank,'legal',rows))),[0xffcb,0xedcb])
        self.assertEqual(list(map(encode,p.register(bank,'Enable',rows))),[0xffff,0xffff])

    def test_exchange(self):
        state = ((11,12),False)
        self.assertEqual(p.fifo(2,'legal',state,(3,55,11)),((12,55),False))
        self.assertEqual(p.fifo(2,'Reject',state,(3,55,11)),((11,12),True))
        bad = p.fifo(2,'legal',state,(3,11,12))
        self.assertEqual(bad,((11,12),True))
        self.assertEqual(p.fifo(2,'Clear',bad,(0,0,0)),state)
