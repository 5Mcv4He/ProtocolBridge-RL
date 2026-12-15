import unittest
from task_families.register_probes_v1.oracle import DEVICES, audit, parse, predict, score


class ProbeSemantics(unittest.TestCase):
    def test_only_integral_data(self):
        for raw in (b'{}', b'[]', b'[[true,1,1,2]]', b'[[1,1.0,1,0]]', b'[[0,0,16,0]]',
                    b'[[0,-1,0,0]]', b'[[0,0,0,4294967296]]', b'[[0,0,0,0]]'*2,
                    b'[[0,0,0,0],[0,0,0,0],[0,0,0,0]]', b'[[1,0,1,0]]'+b' '*512):
            with self.assertRaises(ValueError):
                parse(raw)
        self.assertEqual(parse(b'[[15,4294967295,0,1]]'),[[15,4294967295,0,1]])

    def test_independent_anchors(self):
        probe = [1,0xa50000a5,1,1]
        expected = [(0xa5a55aff,0xfffffffe)]*2 + [
            (0xa5a55a5a,0xfffffffe),(0xa5a55aff,0xffffffff),
            (0xa5a55a5a,0xfffffffe),(0x00a55a5a,0xfffffffe)]
        self.assertEqual([predict(probe,d) for d in DEVICES],expected)
        self.assertEqual(score([probe],'detect',[expected])['reward'],1)
        self.assertEqual(score([probe],'isolate',[expected])['reward'],0)
        expected[1] = (0,0)
        with self.assertRaises(ValueError):
            score([probe],'detect',[expected])

    def test_signatures_across_probes(self):
        rows = [[1,0xa50000a5,1,1],[1,0,0,0]]
        bank = [[predict(r,d) for d in DEVICES] for r in rows]
        for row, obs in zip(rows,bank):
            self.assertEqual(score([row],'isolate',[obs])['reward'],0)
        self.assertEqual(score(rows,'isolate',bank)['reward'],1)

    def test_ledger(self):
        rows = [[0,0,0,0]]
        log = ''.join('PB_OBS 0 %d a5a55a5a ffffffff\n'%i for i in range(6))+'PB_DONE 0 4\n'
        self.assertEqual(audit(log,rows,'detect','public')['reward'],0)
        for corrupt in ('', log+log, log.replace('0 1','0 0'), log.replace('a5a55a5a','xxxxxxxx'),
                        log.replace('0 4\n','0 3\n'),log.replace('DONE 0','DONE 1'),
                        log.replace('ffffffff','fffffffe'),log+'PB_ERROR setup'):
            with self.assertRaises(ValueError):
                audit(corrupt,rows,'detect','public')

    def test_released_signatures(self):
        import xml.etree.ElementTree as ET
        from task_families.register_probes_v1.generate import ROOT, read, GOALS, material
        data = read(ROOT/'experiments/semantic-calibration-v1/public-probes.json')
        image = ET.parse(ROOT/'docs/diagrams/apb-probe-signatures.svg')
        samples = [e.text for e in image.findall('.//{*}g[@class="code"]/{*}text')]
        expected = []
        for row in data['rows']:
            outputs = ['%08x %08x'%predict(row['first_probe'],d) for d in DEVICES[1:]]
            self.assertEqual(outputs,row['observations'])
            expected.extend(outputs)
        self.assertEqual(samples,expected)
        for goal in GOALS:
            for name,text in material(goal).items():
                self.assertEqual((ROOT/'tasks'/('sc1_'+goal+'_v1')/name).read_text(),text)

    def test_space_against_independent_word_equations(self):
        from research.probe_space_v1 import word, census, collisions
        from collections import Counter
        from pathlib import Path
        import json
        rw, clear = Counter(), Counter()
        for s in range(16):
            for pattern in range(256):
                data = sum(1<<b for i,b in enumerate([0,2,5,7,24,26,29,31]) if pattern & 1<<i)
                before = 0xa5a55a5a
                direct = (0xa5 if s&1 else 0) | (0xa5000000 if s&8 else 0)
                reverse = (0xa5 if s&8 else 0) | (0xa5000000 if s&1 else 0)
                valid = (before & ~direct) | (data & direct)
                if (s & 1) == ((s >> 3) & 1):
                    self.assertEqual(valid,(before & ~reverse) | (data & reverse))
                rw[collisions([valid,before & ~(data & direct),valid,
                               (before & ~reverse) | (data & reverse),before & ~(data & reverse)])] += 1
            # At W1C reset, all writable bits start at one. Any selected
            # enabled bit therefore distinguishes assignment from clearing.
            clear[collisions([0,0,int(s!=0),0,0])] += 16
        self.assertEqual(rw,word(0))
        self.assertEqual(clear,word(1))
        self.assertEqual(census(),json.loads(Path('experiments/semantic-calibration-v1/probe-space.json').read_text()))
