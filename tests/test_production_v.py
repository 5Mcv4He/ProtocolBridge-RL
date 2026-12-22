from itertools import product
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import production_audit as audit,production_gate as gate,retest_gate
from research.phase_v import production_overlap as overlap
from research.phase_v import production_policy as policy,production_selection as selection
from research.phase_v.production_entry import PROGRAM,RETEST,DATA,read
from task_families.production_test import design,memory,retention,search,retest


class TestProduction(unittest.TestCase):
    def test_destructive_and_coupled(self):
        faults = dict(zip(memory.FAULTS,retest.history(memory,('U1','UR','UR'))[1],strict=True))
        self.assertEqual(faults['destructive'],'11111110')
        self.assertEqual(faults['coupled'],'11111111')
        self.assertEqual(faults['reverse'],'10111011')
        down = retest.history(memory,('D1','UR'))[1]
        self.assertEqual(down[memory.FAULTS.index('coupled')],'1101')
        self.assertEqual(down[memory.FAULTS.index('reverse')],'1111')

    def test_unobservable_pair(self):
        self.assertEqual(gate.state_check(memory)[0]['aliases'],[['slow','open']])
        pair = design.Contract(memory,'isolate',('slow','open'))
        with self.assertRaisesRegex(ValueError,'No distinguishing'):
            gate.answers(pair)
        for reset in (False,True):
            c = retest.Log(memory,('U1','UR'),'1101',reset)
            self.assertEqual(c.classes,[['slow','open']])
            self.assertEqual(c.answers,((),))
            self.assertFalse(c.classify([['slow'],['open']],())['groups_match'])

    def test_shortest_by_enumeration(self):
        c = next(design.objects())
        def sufficient(word):
            columns = list(zip(*search.observe(memory,word)))
            return bool(columns) and all(columns[i]!=columns[j] for i,j in c.pairs)
        self.assertLessEqual(c.limit,4)
        for n in range(1,c.limit+1):
            good = set(filter(sufficient,product(memory.OPS,repeat=n)))
            self.assertEqual(good,set(gate.answers(c)) if n==c.limit else set())

    def test_retest_timing(self):
        warm,cold = [retest.Log(retention,tuple('HTIPWRU'),'1100000',r) for r in (False,True)]
        self.assertEqual(warm.classes,[['lost'],['late']])
        self.assertEqual(set(warm.answers),{('N',),('S',)})
        self.assertEqual(len(cold.answers[0]),7)
        self.assertEqual(cold.classify(cold.classes,('N',))['separated'],0)
        for job,op in ((warm,'F'),(cold,'T')):
            other = retest.Log(retention,tuple('HSIPWRU'),'1100001',job.restart)
            self.assertEqual(other.answers,(tuple(op+'IPWRU'),))

    def test_reject_bad_deliveries(self):
        c = next(retest.objects())
        for raw in (b'{}',b'[[],[{}]]',b'[[["slow"],["slow"]],[]]',b'[[],["UNK"]]',b' '*513):
            with self.assertRaises(ValueError):
                c.parse(raw)
        with self.assertRaises(ValueError):
            retest.Log(retention,('H',),'01',True).diagnosis
        for ops in (['I'],['P'],['I','H'],[None],[]):
            with self.assertRaises(ValueError):
                design.parse(next(c for c in design.objects() if c.model is retention),
                             design.encode(ops).encode())

    def test_registered_and_reproducible(self):
        rows = list(audit.roster())
        self.assertEqual(len(rows),70)
        self.assertEqual(len({m['problem'] for m,*_ in rows}),70)
        self.assertEqual(len({m['behavior'] for m,*_ in rows}),44)
        self.assertEqual(list(read(DATA/'blind.jsonl')),list(audit.report()))
        self.assertEqual(list(read(DATA/'industry.jsonl')),[audit.industry()])
        self.assertEqual(sum(not r['intersection'] for r in retest_gate.comparison()),9)
        with self.assertRaises(ValueError),TemporaryDirectory() as tmp:
            PROGRAM.bind(dict(rows[0][2],initial='changed'),Path(tmp)/'forged')

    def test_target_intersections_not_just_representatives(self):
        row, = overlap.consume.authenticated(DATA/'overlap.jsonl',
                'e914e50973c5f3b9989ed0caa2523eeee7982132c56af94513b562fe6cba4590')
        labels = [audit.accepted(c) for bank in (design,retest) for c in bank.objects()]
        self.assertEqual(row['overlap'],overlap.collisions(labels))
        self.assertEqual(len(set.union(*labels)),row['canonical_targets'])
        self.assertEqual(row['overlap']['shared']-row['overlap']['same_representative'],4)
        self.assertEqual(row['identities'],overlap.containment.metadata(overlap.V)['identities'])
        self.assertEqual(overlap.canonical(r'[ "U\u0031", "UR"]'),design.encode(['U1','UR']))
        self.assertIsNone(overlap.canonical('not an array'))
        self.assertIsNone(overlap.canonical(' '*512+'[]'))

    def test_screen_and_blind_policy(self):
        rows = list(selection.decisions())
        self.assertEqual(rows,list(read(DATA/'screen.jsonl')))
        kept = {r['task'] for r in rows if r['keep']}
        self.assertEqual(len(kept),33)
        self.assertEqual(sum(len(r['configs']) for r in rows if r['keep']),50)
        receipts = {r['task']:r for r in read(DATA/'policy.jsonl')}
        self.assertEqual(len(receipts),len(rows))
        for a,b in retest_gate.groups():
            self.assertEqual(a.name in kept,b.name in kept)
        for jobs in (design.objects(),retest.objects()):
            cases = list(jobs)
            for model in (memory,retention):
                group = [p for p in cases if p.model==model]
                labels = [audit.accepted(p) for p in group]
                bound,words = policy.dictionary(labels)
                self.assertEqual(bound[0],audit.ceiling(labels,4))
                for p,valid in zip(group,labels,strict=True):
                    r = receipts[p.name]
                    n = next((i for i,w in enumerate(words,1) if w in valid),4)
                    self.assertEqual((r['index'],r['tests']),(n,min(n,3)))
                    self.assertEqual(r['source'],gate.fingerprint(words[n-1]))
                    self.assertEqual(r['reward'],int(words[n-1] in valid))

    @unittest.skipUnless(os.environ.get('PB_IV'),'requires simulator')
    def test_replay_and_reject_changes(self):
        for bank in (PROGRAM,RETEST):
            with TemporaryDirectory() as tmp:
                _,_,p = next(bank.catalog())
                path = Path(tmp)/bank.filename
                out = path.parent/'result'
                g = gate.Grade(p,Path(os.environ['PB_IV']))
                path.write_text(min(audit.accepted(p)))
                r = g.grade(path,out,'terminal')
                self.assertEqual(r['reward'],1)
                g.replay(out,'terminal',r['source_sha256'])
                with self.assertRaises(ValueError):
                    g.replay(out,'public',r['source_sha256'])
                (out/bank.filename).write_text('[]')
                with self.assertRaises(ValueError):
                    g.replay(out,'terminal',r['source_sha256'])


if __name__=='__main__':
    unittest.main()
