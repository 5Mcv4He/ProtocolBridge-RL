from hashlib import sha256
import unittest

from research import cross_model_write_direction as direction
from research.cross_model_ready import ROOT, read, sha


class WriteDirectionTests(unittest.TestCase):
    def test_no_change_before_acceptance(self):
        original = direction.first.BENCH.read_text()
        changed = direction.perturb(original)
        self.assertEqual(changed.count('hwrite=!wr;'),1)
        self.assertEqual(changed.replace(' hwrite=!wr;', ''),original)
        self.assertIn('if(phase>0) begin htrans=0; hwrite=!wr;',changed)
        with self.assertRaises(ValueError):
            direction.perturb(changed)

    def test_source_and_roles(self):
        path = ROOT/'interruptions'/(direction.TRIAL+'.json')
        record = read(path)
        summary = read(ROOT/'write-direction.json')
        self.assertEqual(summary['interruption'],sha(path))
        self.assertEqual(summary['bench'],sha(direction.first.BENCH))
        with self.assertRaises(ValueError):
            direction.variants(dict(record, reward=0))
        variants = direction.variants(record)
        for name,source in variants.items():
            self.assertEqual(sha256(source.encode()).hexdigest(),summary['groups'][name]['source'])
        self.assertEqual(len(set(variants.values())),4)
        self.assertIsNone(summary['original_reward'])
        self.assertEqual(summary['new_model_calls'],0)
        for name in ('standard','registered','both','stable','direction','strobe'):
            for role in direction.first.ROLES:
                r = summary['groups'][name]['outcomes'][role]
                n = len(direction.first.schedule(role))
                self.assertEqual(r['pairs'],n)
                self.assertEqual(r['changed'],n//2 if name=='strobe' else 0)
                self.assertEqual(r['held_pass'],n//2 if name in ('stable','direction') else n)
                self.assertEqual(r['flipped_pass'],n if name in ('standard','registered','both') else n//2)
