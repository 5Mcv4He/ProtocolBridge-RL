from itertools import combinations
import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_v import isolation
from research.phase_v.isolate_entry import ISOLATE
from task_families.fault_separation import design as d,verify
from research.phase_v import radio_gate as radio


class Diagnosis(unittest.TestCase):
    def test_prove_minimum_without_cover_solver(self):
        cases = list(d.objects())
        self.assertEqual(len(cases),18)
        for job in cases:
            table = d.dictionary(job.c)
            universe = range(1<<len(job.c.pins))
            for positions in combinations(universe,job.limit-1):
                observed = {k:tuple(t[i] for i in positions) for k,t in table.items()}
                if job.family==d.MAP:
                    self.assertLess(len(set(observed.values())),len(table))
                else:
                    self.assertTrue(any(observed[f]==observed[job.fault] and table[f]!=table[job.fault]
                                        for f in table))
            for k in ('answer','alternate','extend'):
                patterns = verify.parse(job,job.source(k).encode())
                self.assertEqual(bool(verify.unresolved(job,patterns)),k=='extend')

    def test_replay_including_nonseparating_inputs(self):
        path = Path('experiments/phase-v/isolate-controls.jsonl')
        self.assertEqual(list(isolation.read(path)),json.loads(json.dumps(list(isolation.challenges()))))
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            for item,slot,job in ISOLATE.catalog():
                root = base/item['config']
                _,files,g,replay = ISOLATE.bind(slot,root)
                candidate = files[item['file']]
                for key,expected in [('answer',1),('partial',0),('generate',None)]:
                    candidate.write_text(job.source(key))
                    r = g.grade(candidate,root/key,'terminal')
                    self.assertEqual(r['reward'],expected)
                    self.assertEqual(replay(g,root/key,'terminal',r['source_sha256']),r)
                    (root/key/item['file']).write_bytes(b'')
                    with self.assertRaises(ValueError):
                        replay(g,root/key,'terminal',r['source_sha256'])

    def test_reject_malformed(self):
        p = next(d.objects())
        for data in (b'{}',b'["0010","0010"]',b'["001"]',b'[1010]',b'["xxx0"]'):
            with self.assertRaises(ValueError):
                verify.parse(p,data)

    def test_open_probe_requires_observed_fault(self):
        info = dict(control='no_read_drive',frames=45)
        for bad in (dict(status='compile_error'),dict(status='pass',observations=45),
                    dict(status='counterexample',check='payload',index=1,actual='0',expected='1')):
            with self.assertRaises(ValueError):
                radio.verify(info,bad)
