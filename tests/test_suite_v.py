from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,mock

from research.phase_v import suite,suite_gate,edge_audit
from research.phase_iv6 import panel


class PanelTests(TestCase):
    def test_roster(self):
        entries = suite.roster()
        self.assertEqual(len(entries),122)
        self.assertEqual(len(suite.roster(True)),16)
        self.assertEqual(len({x['family'] for x in entries}),31)
        self.assertEqual(entries[:27],list(map(suite.classic,panel.roster())))
        self.assertEqual(suite_gate.validate(),312)
        self.assertEqual(len({x['slot']['task'] for x in entries[27:]}),95)
        schedule = list(suite.schedule(entries))
        self.assertEqual(len({s['trial'] for i,s in schedule}),610)
        self.assertEqual(set(Counter(i['key'] for i,s in schedule).values()),{5})
        with mock.patch.object(suite,'PIN','0'*64), self.assertRaises(ValueError):
            suite.roster(True)

    def test_export(self):
        item = next(x for x in suite.roster() if x.get('bank')=='properties')
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            for entry in [dict(item,quick=not item['quick']),
                          dict(item,slot=dict(item['slot'],feedback='hidden'))]:
                with self.assertRaises(ValueError):
                    suite.deliver(entry,out/'fake')
            self.assertFalse((out/'fake').exists())
            suite.deliver(item,out/'sample')
            self.assertEqual({x.name for x in (out/'sample').iterdir()},{'spec.md','property.sv'})
            r = suite.evaluate(item,out/'sample/property.sv',out/'independent')
            self.assertNotEqual(r['reward'],1)
            self.assertEqual(r['source'],item['slot']['initial'])
            with self.assertRaises(ValueError):
                suite.evaluate(item,out/'sample/property.sv',out/'independent')

    def test_clock(self):
        from task_families.event_supervision import design,score
        m = score.material(next(design.objects()),'public')
        fixed = edge_audit.separate(m)
        self.assertEqual(fixed[1:],m[1:])
        self.assertIn('reg clk = 0;',fixed[0])
        with self.assertRaises(ValueError):
            edge_audit.separate(fixed)

    def test_blocks_and_sampling(self):
        from research.phase_v import benchmark as b
        from research.phase_iv6.stability import repeats
        items = suite.roster()
        batches = list(b.blocks(items))
        self.assertEqual(len(batches),55)
        self.assertEqual([pair for _,pairs in batches for pair in pairs],list(suite.schedule(items)))
        subset = [dict(trial=str(i),config='one',provider='p',model='m',
                       family='a',reward=v) for i,v in enumerate((1,0,None,0,0))]
        sample = repeats(subset)['pass_at']
        self.assertAlmostEqual(sample[1]['mean'],.2)
        self.assertAlmostEqual(sample[3]['mean'],.6)
        self.assertEqual(sample[5]['mean'],1)
        self.assertNotIn(5,repeats(subset[:4])['pass_at'])
        self.assertIsNone(b.sensitivity(subset,'family'))
        subset[0]['family'] = 'b'
        self.assertEqual(b.sensitivity(subset,'family')['equal'],.5)
        with self.assertRaises(ValueError):
            b.summarize(subset,items)
