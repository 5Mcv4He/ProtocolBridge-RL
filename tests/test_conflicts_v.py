from collections import Counter
from pathlib import Path
import os
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6.coverage import digest,read
from research.phase_v import blind_rtl,combine_edits,conflicts as cf,counterfactual as panel
from research.phase_v import rule_pairs as clock,shortcut,release

DATA = release.DATA/'results'


class CounterfactualTests(unittest.TestCase):
    def test_control_observations(self):
        cf.audit()
        for p in cf.design.cells():
            self.assertTrue(panel.crossing(p))
            self.assertEqual(cf.behavior(p,p.source('shared')),cf.behavior(p,p.source('rewrite')))
            self.assertNotEqual(p.source('shared'),p.source('rewrite'))
            for arm in panel.SHARED:
                self.assertEqual(p.source(arm),cf.design.Cell(p.family,not p.policy).source(arm))

    def test_separating_edges(self):
        for family,row,want in [
                ('fifo',(0,1,1,1,0),[(0,0),(1,1)]),
                ('status',(0,1,1,1,1),[(0,0),(0,1)]),
                ('lease',(0,1,1,1,1,0),[(0,0),(1,1)]),
                ('divider',(0,1,1,0,1),[(0,0),(0,1)])]:
            self.assertEqual([cf.design.Cell(family,k).expected(row) for k in (False,True)],want)

    def test_prompts(self):
        samples = list(panel.prompts())
        self.assertEqual(len({s['problem'] for s in samples}),64)
        for r in samples:
            self.assertEqual(set(r),{'problem','messages'})
            self.assertEqual([x['role'] for x in r['messages']],['system','user'])
            self.assertNotIn('conflict_',str(r['messages']))

    def test_nonvacuous_pairs(self):
        p = cf.design.Cell('fifo',False)
        q = cf.design.Cell('fifo',True)
        a,b = cf.truth(p),cf.truth(q)
        self.assertTrue(panel.diff(p,a,b)['exact_response'])
        self.assertFalse(panel.diff(p,a,a)['exact_response'])
        self.assertFalse(panel.diff(p,a,(b[0]^1,b[1]))['exact_response'])
        self.assertEqual(panel.diff(p,None,b),{})

    def test_strict_panel(self):
        zeros = [dict(problem=r['problem'],answer=None) for r in panel.prompts()]
        with self.assertRaises(ValueError):
            panel.summarize(zeros[:-1],None)
        with self.assertRaises(ValueError):
            panel.summarize(zeros+[zeros[0]],None)
        zeros[0]['answer'] = 'initial $finish;'
        result = panel.summarize(zeros,None)
        self.assertEqual(Counter(x['category'] for x in result['details']),
                         {'not_submitted':63,'invalid_submission':1})
        self.assertTrue(all(r['same'] is None and not r['both'] for r in result['pairs']))

    def test_ambiguous_inputs(self):
        data = [{'x':1,'y':2},{'x':1,'y':3},{'x':2,'y':4},{'x':2,'y':4}]
        self.assertEqual(shortcut.ambiguity(data,'x','y'),dict(classes=2,unique=2,lookup_ceiling=3))
        info, = read(DATA/'shortcut.jsonl')
        self.assertEqual(info['scores'],list(shortcut.measured()))
        self.assertEqual(info['summary'],list(shortcut.audit(info['scores'])))
        self.assertEqual(info['catalog'],list(shortcut.exposure(shortcut.catalog.extended_inventory())))
        self.assertEqual(len(info['observed']),27)

    def test_combining(self):
        edits = [(('A','B'),),(('B','C'),)]
        self.assertEqual(combine_edits.combine('A B',edits),('B C',2))
        self.assertEqual(combine_edits.combine('A A',edits),('A A',0))
        self.assertEqual(blind_rtl.predict('A',edits),('B',1))
        self.assertEqual(blind_rtl.predict('A A',edits),('A A',0))

    def test_clocked(self):
        path = DATA/'rule-pairs.jsonl'
        self.assertEqual(digest(path),clock.PIN)
        entries = list(read(path))
        self.assertEqual(len(entries),62)
        self.assertEqual(len({k for r in entries for k in r['problems']}),124)
        self.assertEqual(sum(bool(r['parent']) for r in entries),58)
        for (bank,p,q),entry in zip(clock.pairs(),entries,strict=True):
            self.assertEqual([p.name,q.name],entry['tasks'])
            mats = clock.surfaces(bank,p,q)
            self.assertEqual([clock.fingerprint(m[1]) for m in mats],entry['vectors'])
            self.assertNotEqual(mats[0][1],mats[1][1])
        with TemporaryDirectory() as tmp:
            wrong = Path(tmp)/'copy'
            wrong.write_bytes(path.read_bytes()+b' ')
            with self.assertRaises(ValueError):
                clock.resolve(wrong,entries[0]['problems'][0])

    @unittest.skipUnless(os.getenv('PB_IV'),'Icarus prefix needed')
    def test_independent_rescore(self):
        result = panel.summarize(panel.controls('reference'),Path(os.environ['PB_IV']))
        self.assertEqual(len(result['details']),64)
        self.assertTrue(all(r['both'] for r in result['pairs']))
        self.assertEqual(sum(x.get('exact_response',False) for x in result['pairs']),16)

    def test_receipt_counts(self):
        from research.phase_v import shortcut_report
        self.assertEqual(len(list(shortcut_report.industrial())),16)
        receipts = list(read(DATA/'rule-checks.jsonl'))
        self.assertEqual(len(receipts),620)
        self.assertEqual(Counter(r['reward'] for r in receipts),{0:372,1:248})
        self.assertEqual(Counter(r['problem'] for r in receipts),
                         {k:5 for x in read(DATA/'rule-pairs.jsonl') for k in x['problems']})
        for r in receipts:
            self.assertEqual(r['panel'],clock.PIN)
            self.assertEqual(r['reward'],int(all(x=='pass' for x in r['checks'])))
            if r['reward']:
                self.assertEqual(len(r['checks']),4)
        study, = read(DATA/'shortcut-report.jsonl')
        for key,r in study['audits'].items():
            self.assertEqual(r['pin'],digest(DATA/(key+'.jsonl')))
        self.assertEqual(len({r['trial'] for r in study['observed']}),1288)
        self.assertEqual(study['audits']['combined-edits']['correct'],328)
        self.assertEqual(study['audits']['transfer-edits']['correct'],84)

    def test_t1_pairing(self):
        from research.phase_v.t1_review import summary
        rows = [dict(scheme=s,object='x',contract=c,seed=i,original=True,shared=c==0)
                for s in ('canonical','neutral') for i in (21,22,23) for c in range(60)]
        self.assertEqual([r['stable'] for r in summary(rows)],[1,1])
        with self.assertRaises(ValueError):
            list(summary(rows[:-1]))
