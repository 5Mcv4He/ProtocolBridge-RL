import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.cross_model_append import produce, extract, extension, collisions, contract, Bound
from research.bridge_phase.challenge import review
from research.bridge_phase.generate import PARENTS
from research.cross_model_v1.episode import read,sha


class Append(unittest.TestCase):
    def test_real_collisions(self):
        for service,mechanism in [('deepseek','reverse'),('qwen','reserved_write')]:
            data=extract(service)
            self.assertEqual(data['pair'],['direct',mechanism])
            self.assertFalse(collisions(contract(),data['positive']))
            self.assertEqual(collisions(contract(),data['negative']),[data['pair']])
            self.assertTrue(extension(json.dumps(data['positive']).encode(),data['prefix']))
            self.assertTrue(extension(json.dumps(data['negative']).encode(),data['prefix']))
            for value in [data['raw'], b'[]', b'{}', b'not-json',
                          json.dumps(data['positive'][::-1]).encode(),
                          json.dumps(data['prefix']+[[12,1,True]]).encode(),
                          json.dumps(data['positive']+[[12,1,0]]).encode()]:
                self.assertFalse(extension(value,data['prefix']))
            with TemporaryDirectory() as tmp:
                d=Path(tmp)/'start'
                name=produce(d,service)['task_id']
                self.assertNotIn(service,name)
                self.assertEqual(sha(d/'tests.json'),data['source'])
                self.assertEqual(len(list(d.iterdir())),2)

    def test_no_hardware_for_invalid_prefix(self):
        class Mock:
            c=contract()
            goal='isolate'
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            src=d/'tests.json'
            start=extract('deepseek')
            src.write_bytes(start['raw'])
            api=Bound(Mock(),None,start)
            result=api.grade(src,d/'out','terminal')
            self.assertIsNone(result['reward'])
            self.assertEqual(result,api.review(d/'out','terminal',sha(src)))
            with self.assertRaises(ValueError):
                api.review(d/'out','public',sha(src))

    def test_matched_phase_challenge(self):
        evidence=review()
        self.assertEqual(evidence,read(PARENTS/'phase-controls.json')['challenge_review'])
        self.assertEqual(evidence['setup_bypass'],dict(random_only=4,extended=0))
