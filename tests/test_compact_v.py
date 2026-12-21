from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from research.phase_v import compact,portable
from task_families.pulse_controls import design as d, verify


def encoding(chat):
    # Intentionally simple boundary fixture. Published lengths require the exact pinned codec.
    return list(json.dumps(chat,sort_keys=True,separators=(',',':')).encode()[:-1])


class CompactTests(unittest.TestCase):
    def test_informative_controls(self):
        receipts = list(compact.examples())
        self.assertEqual(len(receipts),127)
        self.assertEqual(Counter(r['expect']['status'] for r,_,_ in receipts),
                         {'pass':50,'counterexample':77})
        for p,k,role in d.enroll():
            outcome = portable.compare(p,d.source(p,k),d.source(p,'alternate'))
            self.assertTrue(outcome['fixed'])
            self.assertFalse(outcome['regressed'] or outcome['errors'])

    def test_projections(self):
        rows = portable.build(encoding)
        self.assertEqual(len(rows),28)
        claims = {c['relation']:c for c in portable.exposure(rows)}
        self.assertEqual(claims['new_draft']['matching_train']['label'],3)
        self.assertEqual(claims['independent_rule']['matching_train']['behavior'],0)
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'out'
            pin = portable.export(rows,out)
            for part,n in [('train',8),('diagnostic',14),('evaluation',6)]:
                view = portable.load(out,pin,part,encoding)
                self.assertEqual(len(view),n)
                for row in view:
                    self.assertEqual(len(row['messages']),3 if part=='train' else 2)
                    if part!='train':
                        self.assertFalse({'target','behavior','answer','label','errors','fixed'}&row.keys())
            with self.assertRaises(FileExistsError):
                portable.export(rows,out)
            (out/'evaluation/examples.jsonl').write_text('{}')
            with self.assertRaises(ValueError):
                portable.load(out,pin,'evaluation',encoding)

    def test_model_code_boundary(self):
        p = next(d.enroll())[0]
        for case in (b'assign hit = rst ^~ valid;',b'assign hit = hit;',
                     b'assign hit = valid; initial $finish;',b'assign hit = 2;'):
            with self.assertRaises(d.logic.Invalid):
                verify.prepare(p,case,'terminal')

    def test_qualified_differences(self):
        for c in compact.objects().values():
            for role in ('public','terminal','heldout'):
                _,_,obs = verify.prepare(c,d.source(c,'good').encode(),role)
                self.assertEqual(obs['observations'],len(c.space.rows))
            candidate = d.source(c,'reset').encode()
            _,_,negative = verify.prepare(c,candidate,'terminal')
            self.assertEqual(negative['status'],'counterexample')
            index = len(c.space.rows)-1-negative['index']
            self.assertEqual(c.space.rows[index][0],1)
