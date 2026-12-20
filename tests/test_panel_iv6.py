from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from research.phase_iv6 import panel


class Standard(TestCase):
    def test_frame(self):
        rows = panel.roster()
        self.assertEqual(len(rows),27)
        self.assertEqual(len({r['config'] for r in rows}),27)
        self.assertEqual(len({r['family'] for r in rows}),11)
        self.assertEqual(len({r['slot']['task'] for r in rows}),24)
        self.assertEqual(len(panel.roster(True)),7)
        self.assertEqual({r['feedback'] for _,r in panel.schedule(rows)},{'category'})
        blocks = list(panel.schedule(rows))
        self.assertEqual(len(blocks),135)
        self.assertEqual(len({s['trial'] for _,s in blocks}),135)
        self.assertEqual(set(Counter(r['config'] for r,_ in blocks).values()),{5})
        for item,s in blocks:
            self.assertEqual(item['slot'],dict(s,trial=item['slot']['trial']))

    def test_no_silent_change(self):
        with mock.patch.object(panel,'PIN','a'*64):
            with self.assertRaises(ValueError):
                panel.roster()
        x = panel.roster()[-1]
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/'exposed'
            forged = dict(x,slot=dict(x['slot'],feedback='oracle'))
            with self.assertRaises(ValueError):
                panel.export(forged,dest)
            self.assertFalse(dest.exists())
            panel.export(x,dest)
            self.assertEqual({p.name for p in dest.iterdir()},{'spec.md',x['file']})
            with self.assertRaises(FileExistsError):
                panel.export(x,dest)

    def test_label_and_verifier_must_match(self):
        x = panel.roster()[-1]
        record = dict(x['slot'],file=x['file'],config=x['config'],family=x['family'],
                      runtime='direct',provider='deepseek',model='deepseek-flash')
        self.assertTrue(panel.compatible(x, record))
        for k in ('feedback','verifier','spec','initial','model','runtime','provider','file'):
            self.assertFalse(panel.compatible(x,dict(record,**{k:'changed'})))

    def test_weighting_and_failures(self):
        from research.phase_iv6.comparison import report
        items = panel.roster()[:3]
        rows = []
        for n,x in enumerate(items):
            for i in range(n+1):
                rows.append(dict(x['slot'],file=x['file'],config=x['config'],family=x['family'],
                                 trial=f'{n}-{i}',runtime='direct',model='deepseek-flash',provider='deepseek',
                                 submitted=n!=2,reward=[1,0,None][n]))
        summary = report(items,rows)
        self.assertEqual(summary['totals']['success'],1)
        self.assertEqual(summary['totals']['submitted'],3)
        self.assertEqual(summary['totals']['null'],3)
        self.assertEqual(summary['breakdown']['enrollment']['raw_equal'],1/3)
        self.assertEqual(summary['breakdown']['source_family']['raw_equal'],1/6)
        with self.assertRaises(ValueError):
            report(items,rows[:3])

    def test_published_controls(self):
        from research.phase_iv6 import panel_check
        self.assertTrue(panel_check.validate(panel.roster()))
        with mock.patch.object(panel_check,'PIN','0'*64):
            with self.assertRaises(ValueError):
                panel_check.validate(panel.roster())
