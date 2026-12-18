from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from research.phase_ii import consumer,dataset


class PublicBundle(unittest.TestCase):
    def test_release_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'delivery'
            pin=dataset.export(root,['pilot'],archived=True)
            self.assertEqual(pin,'521a72e55ada443c52383b1cfb9853b3d644c13d9030fd8417d1ca822de0d033')
            out=subprocess.check_output([sys.executable,'-IS','consumer.py','.', '--sha256',pin],
                                        cwd=root,env={},text=True)
            counts=json.loads(out)
            self.assertEqual(counts['conditions'],150)
            self.assertEqual(counts['cohorts']['primary']['candidate'],535)
            self.assertEqual(counts['cohorts']['pilot']['tokens'],348718)
            views=Counter()
            for task,row in consumer.load(root,pin):
                for key in ('solutions','failures','trajectories','evaluation'):
                    if consumer.view(task,row,key) is not None:
                        views[key]+=1
            self.assertEqual(views,dict(solutions=540,failures=355,trajectories=879,evaluation=896))
            path=root/'tasks.jsonl'
            path.write_bytes(path.read_bytes()+b' ')
            with self.assertRaises(ValueError):
                next(consumer.load(root,pin))

    def test_current_delivery_matches_new_cohorts(self):
        from research.phase_ii import rollup
        report=rollup.report()
        self.assertEqual(report['factorial']['n'],96)
        self.assertEqual(report['factorial']['conditions'],16)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'combined'
            pin=dataset.export(root,list(rollup.ALL))
            self.assertEqual(pin,'0f1de6791185d52989be4677ad03a2f0f28b412f665431e1d88bdafcaf325085')
            counts=json.loads(subprocess.check_output(
                [sys.executable,'-IS','consumer.py','.', '--sha256',pin],cwd=root,env={},text=True))
            self.assertEqual(counts['conditions'],163)
            primary=counts['cohorts'].pop('primary')
            self.assertEqual((primary['records'],primary['candidate']),(888,519))
            self.assertEqual(set(counts['cohorts']),set(report['cohorts']))
            total=Counter()
            for name,c in counts['cohorts'].items():
                total.update(c)
                r=report['cohorts'][name]
                for k,f in [('records','n'),('success','successes'),('null','null'),
                            ('repair','repairs'),('tokens','tokens'),('submitted','submitted')]:
                    self.assertEqual(c.get(k,0),r[f],(name,k))
            self.assertEqual([total[k] for k in ('records','reviewed','success','failure','null','repair')],
                             [124,122,50,59,15,15])
