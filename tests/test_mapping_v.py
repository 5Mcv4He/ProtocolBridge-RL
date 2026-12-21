import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v.mapping_entry import MAPPING
from research.phase_v import mapped
from task_families.mapped_audit import design,verify,cells


class Mapped(unittest.TestCase):
    def test_actual_gate(self):
        MAPPING.audit()
        for t in design.objects():
            for k in ('answer','alternate','repair'):
                self.assertEqual(verify.check(t,t.source(k).encode()),k!='repair')
            if t.goal!='diagnose':
                costs = list(t.feasible())
                for price,ids in costs:
                    self.assertEqual(verify.check(t,json.dumps(ids).encode()),price==min(costs)[0])
                self.assertFalse(verify.check(t,b'[0]'))
            with self.assertRaises(ValueError):
                verify.check(t,b'[true]')

    def test_boundaries(self):
        before,after = [list(mapped.read(design.ROOT/f'mapping-{k}.jsonl')) for k in ('before','open')]
        for case,a,b in zip(cells.cases(),before,after,strict=True):
            self.assertEqual(a['source'],b['source'])
            self.assertEqual(a['vectors'],mapped.fingerprint(mapped.vectors(*case,legacy=True)[1]))
            self.assertEqual(sorted(mapped.vectors(*case,legacy=True)[1].splitlines()),
                             sorted(mapped.vectors(*case)[1].splitlines()))
        self.assertEqual([a['task'] for a,b in zip(before,after)
                          if a['observation']['status']!=b['observation']['status']],['syndrome_0_hold'])

    def test_tamper(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            _,s,t = next(MAPPING.catalog())
            _,files,g,replay = MAPPING.bind(s,p/'input')
            src = files['partition.json']
            src.write_text(t.source('answer'))
            r = g.grade(src,p/'audit','terminal')
            self.assertEqual(replay(g,p/'audit','terminal',r['source_sha256'])['reward'],1)
            (p/'audit'/'partition.json').write_text('[]')
            with self.assertRaises(ValueError):
                replay(g,p/'audit','terminal',r['source_sha256'])
