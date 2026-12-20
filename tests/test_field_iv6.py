import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6 import activities, field, field_pins


class IndustrialCalibration(unittest.TestCase):
    def test_complete_and_reversed(self):
        roster = activities.cases()
        groups = list(activities.batches(roster))
        keys = [s['condition'] for _,batch in groups for s in batch]
        self.assertEqual(len(keys),120)
        self.assertCountEqual(keys[:60],roster.keys())
        self.assertEqual(keys[:60],keys[60:][::-1])
        self.assertEqual(len({s['trial'] for _,batch in groups for s in batch}),120)

    def test_bind_to_public_revision(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root/'pair').mkdir()
            index = root/'index'
            jobs = root/'jobs'
            test = dict(evaluation_role='public',source_sha256='1'*64,category='compile_error',reward=None)
            doc = dict(slot=dict(task='a',trial='t'),audit=dict(submitted=False),
                       public={'public-03':test},seal='2'*64,times={'public-03':dict(role='public',seconds=3)})
            sha = field.freeze(root/'pair/records.jsonl',[doc])
            seal = root/'pair/seal.json'
            seal.write_text(json.dumps(dict(evidence=sha)))
            field.freeze(index,[dict(batch='pair',seal=field.digest(seal))])
            job = dict(trial='t',task='a',phase='public-03',category='compile_error',reward=None,
                       role='public',seconds=3,source='1'*64,receipt='2'*64,seal='3'*64,
                       logs=[dict(stage='compile',sha='5'*64)])

            def link(*entries):
                jobs.write_text(''.join(json.dumps(e)+'\n' for e in entries))
                return list(field.industrial(root,index,field.digest(index),jobs,field.digest(jobs)))

            self.assertEqual(link(job)[0][1]['logs'],['compile'])
            for patch in (dict(phase='reserved'),dict(source='4'*64),dict(role='terminal'),
                          dict(seconds=4),dict(reward=1),dict(receipt='6'*64)):
                with self.assertRaises(ValueError):
                    link(dict(job,**patch))
            for group in ([],[job,job]):
                with self.assertRaises(ValueError):
                    link(*group)

    def test_open_compile_error_is_not_a_confirmed_fault(self):
        self.assertEqual(field_pins.outcome(dict(reward=0,observation=dict(status='compile_error'))),
                         'compile_error')
        self.assertEqual(field_pins.outcome(dict(reward=1,observation=dict(status='ownership'))),
                         'inspect difference')
