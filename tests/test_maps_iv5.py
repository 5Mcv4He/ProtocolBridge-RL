from unittest import TestCase
from pathlib import Path
from collections import Counter
import json
from research.phase_iv5 import trim, consumer, sweep, maps, bit_walk, preservation, suite, effects
from research.phase_iv5.matched import v


class Maps(TestCase):
    def test_control_linkage(self):
        records = v.read(trim.GATE)
        self.assertEqual(Counter(x['reward'] for x in records),{1:222,0:306,None:138})
        self.assertEqual(len(list(trim.catalog())),46)
        self.assertEqual(len({s['trial'] for s in suite.slots('trim')}),460)
        for _,(slot,p,text) in trim.catalog().items():
            if slot['origin']=='blank':
                continue
            opts = trim.origins()[slot['parent_trial']][2]
            self.assertEqual(maps.signature(slot,text,text),{'capacity'})
            if not opts:
                self.assertEqual(slot['origin'],'rewrite')
                continue
            candidate = json.dumps(opts[0])
            self.assertEqual(maps.signature(slot,candidate,text),set())
            permuted = json.dumps(opts[0][::-1])
            self.assertEqual(maps.signature(slot,permuted,text),
                             {'ordering'} if slot['origin']=='trim' else set())
            self.assertTrue(maps.signature(slot,json.dumps(opts[0][1:]),text))
            obs = trim.fault_map(slot,candidate)
            self.assertTrue(all('1' in column for column in zip(*obs['detections'],strict=True)))
            self.assertIsNone(maps.signature(slot,'{}',text))

    def test_real_public_gap(self):
        r,d = next((r,d) for r,d in consumer.read('trailer',set()) if r['trial']==sweep.NEW)
        self.assertTrue(r['public_gap'])
        self.assertEqual(r['reward'],0)
        audit = v.read(consumer.ROOT/'bit-audit.json')
        trial = next(x for x in audit if x['trial']==r['trial'])
        self.assertEqual(trial['sha'],r['source'])
        self.assertEqual(trial['judge'],v.sha(Path(bit_walk.__file__)))
        self.assertEqual(trial['result']['index'],2)
        self.assertEqual(len(suite.slots('sweep')),56)
        self.assertEqual(len({s['condition'] for s in sweep.panel()}),7)

    def test_crc_vectors(self):
        streams = set()
        for role in sweep.trailer.ROLES:
            _,data,n = sweep.vectors(role)
            streams.add(data)
            self.assertEqual(n,34)
            raw = bytes.fromhex(data)
            self.assertEqual(len(raw),256*n)
            for i in range(n):
                block = raw[i*256:i*256+256]
                rem = bit_walk.tail_check.checksum(block[:-2])^int.from_bytes(block[-2:],'little')
                self.assertEqual(rem,0 if i%17==0 else 1<<(i%17-1))
        self.assertEqual(len(streams),3)

    def test_counts(self):
        rows = list(consumer.read('progress',set()))
        self.assertEqual(len(rows),260)
        stats = effects.contrast('progress',rows)
        self.assertEqual([stats['arms'][i]['success'] for i in (0,1)],[14,7])
        for _,d in rows:
            preservation.audit(d)
