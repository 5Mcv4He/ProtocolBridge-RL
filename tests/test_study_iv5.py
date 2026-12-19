import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iv5 import consumer, faults, preservation, progress, study, status


class StudyTests(unittest.TestCase):
    def test_controls(self):
        for p in faults.a.inventory().values():
            truth, masks, minimum = preservation.oracle(p.name)
            for text,observed in truth.items():
                self.assertEqual(observed,p.read(text))
                expected = {pin for i,pin in enumerate(p.sites)
                            if faults.a.c.masks(p)[text] & (1<<i)}
                self.assertEqual(masks[text],expected)
            self.assertEqual(len(faults.fixed(p)),minimum)
            for goal in faults.GOALS:
                self.assertIsNone(faults.decode(p,goal,'[true]'))
                self.assertIsNone(faults.decode(p,goal,'[]'))
                self.assertIsNone(preservation.obligations(dict(kind='pin_atpg',task=p.name,
                                                              origin=goal),'[false]'))

    def test_base_data(self):
        rows = consumer.audit('capacity')
        a = study.factorial(rows)
        self.assertEqual([a['arms'][k]['submitted'] for k in ('10x2','10x4','16x2','16x4')],
                         [19,6,28,27])
        with self.assertRaises(ValueError):
            study.factorial(rows[:-1])
        for name in ('patterns','cones'):
            self.assertEqual(sum(g['rechecked'] for g in preservation.summary([name]).values()),
                             sum(r['submitted'] for r in consumer.audit(name)))

    def test_integrity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for ext in ('json','jsonl'):
                p = consumer.ROOT/('patterns.'+ext)
                (root/p.name).write_bytes(p.read_bytes())
            with (root/'patterns.jsonl').open('ab') as f:
                f.write(b' ')
            with self.assertRaises(ValueError):
                consumer.audit('patterns',root)
        d = next(d for r,d in consumer.read('cones',set()) if r['submitted'])
        d['submission'] += ' '
        with self.assertRaises(ValueError):
            preservation.audit(d)

    def test_matched_policies(self):
        for rows,flag in [(list(progress.panel()),'policy'),(list(status.panel('workspace')),'status'),
                          (list(status.panel('reserve')),'status')]:
            self.assertEqual(len({s['trial'] for s in rows}),len(rows))
            for left,right in zip(rows[::2],rows[1::2],strict=True):
                for k in ('condition','task','initial','feedback','verifier','spec'):
                    self.assertEqual(left[k],right[k])
                if flag=='policy':
                    self.assertEqual(left['limits'],right['limits'])
                    self.assertEqual({left[flag],right[flag]},{'class','counts'})
                else:
                    self.assertNotEqual(left['limits'][flag],right['limits'][flag])
                    self.assertEqual(dict(left['limits'],status=right['limits'][flag]),right['limits'])
