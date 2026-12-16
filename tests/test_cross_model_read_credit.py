from copy import deepcopy
import json
import unittest

from research import cross_model_queue as queue
from research import cross_model_read_credit as credit
from research import cross_model_trim_signal as trim


class CreditReplay(unittest.TestCase):
    def test_old_miss_and_independent_challenge(self):
        panel=queue.read(queue.HOME/'paired-study/queue-replay.json')
        self.assertEqual(queue.verify(panel)['simulations'],204)
        for label in ('77','bad_read_pointer'):
            runs=panel['records'][label]['runs']
            self.assertEqual([r['first'] for r in runs[:2]],[None,None])
            self.assertEqual(runs[2]['first'],'read_address')
        panel['records']['reference']['runs'][2]['observed']['same_edge_ar']=0
        with self.assertRaises(ValueError):
            queue.verify(panel)

    def test_exhaustive_repair(self):
        data=queue.read(credit.OUTPUT)
        self.assertEqual(credit.verify(data),dict(compiles=16,simulations=64,solutions=1))
        self.assertEqual(len({row['source'] for row in data['records'].values()}),16)
        for k in ('0010','1101'):
            self.assertTrue(all(r['first'] for r in data['records'][k]['runs']))
        for k in ('0010','0011'):
            forged=deepcopy(data)
            forged['records'][k]['runs']=data['records']['1100']['runs']
            with self.assertRaises(ValueError):
                credit.verify(forged)

    def test_only_typed_choices(self):
        raw=json.dumps(credit.START).encode()
        self.assertEqual(credit.decode(raw),credit.SOURCE.read_bytes())
        for changed in (raw[:-1]+b',"retire": true}',raw.replace(b'true',b'1'),b'[]',
                        raw[:-1]+b',"initial": "allowed"}',raw+b' '*513):
            with self.assertRaises(ValueError):
                credit.decode(changed)

    def test_trim_signal_is_posthoc(self):
        rows=trim.study()['results']
        for provider, record in rows.items():
            tests=record['tests'].values()
            self.assertFalse(record['publicly_tested'])
            self.assertEqual(record['reachable_minima'],12)
            self.assertTrue(all(not t['delivered_direction'] for t in tests))
            self.assertEqual(sum(t['offline']['distinct']==4 for t in tests),4 if provider=='deepseek' else 3)
        file=trim.BASE/'training'/f'deepseek-{trim.KEY}.json'
        for field,bad in [('distinct_signatures',3),('evaluation_role','heldout'),('grader_sha256','')]:
            changed=deepcopy(rows['deepseek'])
            changed['tests']['public-04']['public_fields'][field]=bad
            with self.assertRaises(ValueError):
                trim.analyze(file,proof=changed)
