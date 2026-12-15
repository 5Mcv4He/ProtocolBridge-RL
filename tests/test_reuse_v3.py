import json
import unittest

from research.diagnostic_queue_v3 import report
from research.diagnostic_reuse_v3 import (
    HOME, PLAN, REPORT, design, parse, read, sha, shift, study,
)


class Replay(unittest.TestCase):
    def test_actual_controls(self):
        self.assertEqual(design(),read(PLAN))
        data = read(REPORT)
        self.assertEqual(data['plan'],sha(PLAN))
        self.assertEqual(len({r['evidence_sha256'] for r in data['jobs']}),3)
        self.assertEqual([r['reward'] for r in data['jobs']],[1,1,0])
        for item,row in zip(read(PLAN)['jobs'],data['jobs']):
            expected = item['expected']
            self.assertEqual(row['source_sha256'],expected['digest'])
            self.assertTrue(row['verification_complete'])
            self.assertEqual((row['evaluation_role'],row['compile_exit'],row['simulation_exit']),('public',0,0))
            self.assertEqual((row['detected'],row['distinct_signatures'],row['reward']),
                             (expected['detected'],expected['distinct'],expected['passed']))

    def test_preserve_input(self):
        _,probes = study()
        for key in read(PLAN)['jobs']:
            c,_,raw,moved = probes[key['trial'],key['target']]
            if key['mode']=='literal':
                self.assertEqual(raw,moved)
                continue
            source = json.loads(raw)
            target = parse(c,moved)
            self.assertEqual([v[1:] for v in source],[v[1:] for v in target])
            self.assertEqual(len({y[0]-x[0] for x,y in zip(source,target)}),1)
            self.assertEqual(shift(moved,c,c),moved)
        self.assertEqual(read(PLAN)['jobs'][-1]['expected']['missed'],['reserved_write'])

    def test_queue(self):
        out = report()
        self.assertEqual(out,read(HOME/'results/queue.json'))
        self.assertEqual(out['skipped'],['av3-e-00'])
        self.assertEqual(len(set(i['group'] for i in out['queue'])),15)
        self.assertEqual(sum(t['pairs'] for t in out['pairs'].values()),171)
        for item in out['queue']+out['aliases']:
            n = out['pairs'][item['domain']]['unique_files']
            self.assertEqual(len(item['matches'])+len(item['failures'])+item['inapplicable'],n)

    def test_failed_delivery_three_obligations(self):
        from research.fifo_objectives_v3 import report as objectives
        row = objectives()
        self.assertEqual(row,read(HOME/'results/fifo-objectives.json'))
        self.assertEqual(row['terminal']['reward'],0)
        self.assertEqual(row['terminal']['distinct_signatures'],5)
        self.assertEqual({k:min(map(int,v)) for k,v in row['offline']['counts'].items()},
                         dict(detect=6,isolate=10,shortest_exchange=4))
