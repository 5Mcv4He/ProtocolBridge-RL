"""Offline controls for transfer, evaluation order, data dose, prompt and patch isolation."""
import itertools
import unittest
from collections import Counter
from research.phase_vi.pipeline import read
from research.phase_vii.generalization import adaptive,execution,priority,paired,judge,review,curriculum
from research.phase_vii.generalization.holdout import REPORT,audit


class TransferTests(unittest.TestCase):
    def test_rebuild(self):
        frozen=read(REPORT/'summary.json')
        self.assertEqual(frozen,review.report(frozen))

    def test_source_collision(self):
        data=read(REPORT/'sources.json')
        data['panel'][3]['pair']=data['panel'][0]['pair'][::-1]
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            audit(data)

    def test_balanced_labels(self):
        for dataset in (curriculum.training(),paired.joint(),priority.curriculum()):
            control=next(iter(dataset.values()))
            for rows in dataset.values():
                self.assertEqual(len(set(r['prompt'] for r in rows)),192)
                self.assertEqual([r['answer'] for r in rows],[r['answer'] for r in control])
                self.assertEqual(Counter(str(r.get('start')) for r in rows),
                                 Counter(str(r.get('start')) for r in control))

    def test_read_only_and_restricted_delivery(self):
        source='module target(input a,b,output x,y); endmodule'
        legal='assign x = a && b;'
        self.assertTrue(judge.allowed(legal,'x',source))
        for text in ['assign x = y; assign y = a;', 'assign x = f(a);','assign x = x;',
                     'assign x = $random;', 'assign y = 1;', 'assign x = unknown;',
                     legal+'\ninitial $finish;', 'assign x = a++;']:
            self.assertFalse(judge.allowed(text,'x',source))
        self.assertIsNone(paired.extract(legal,['x','y'],source))
        self.assertIsNone(paired.extract(legal+legal,['x','y'],source))
        self.assertEqual(paired.extract(legal+' assign y = a;',['x','y'],source),[legal,'assign y = a;'])

    def test_require_diagnostic_action(self):
        for order in itertools.permutations(range(4)):
            m=[[0,0,1],[0,1,1],[1,0,0],[1,0,1]]
            mat=[m[i] for i in order]
            panel=[dict(object='unit',group='custom',trials=[dict(ids=order,matrix=mat)])]
            checks=[dict(object='unit',variant=i,scores=[dict(reward=int(not i))]*2) for i in order]
            q,l=adaptive.questions(mat,'unit/0')
            qs=dict(table=q,identify=l)
            gold={s:[[1-r['truth'],r['truth']] for r in nodes] for s,nodes in qs.items()}
            def play():
                return list(execution.replay(panel,checks,qs,gold,'table'))[0]
            self.assertTrue(play()['passed'])
            gold['table'][0].reverse()
            self.assertIsNone(play()['selected'])
            gold['table'][0].reverse()
            for pair in gold['identify']:
                pair.reverse()
            self.assertFalse(play()['passed'])
            self.assertIsNotNone(play()['selected'])

    def test_ambiguous_or_unreachable(self):
        with self.assertRaises(ValueError):
            adaptive.questions([[0,0,0]]*4,'bad')
        with self.assertRaises(ValueError):
            adaptive.questions([[0,0,0],[0,1,1],[1,0,1],[1,1,0]],'bad')

    def test_priority_conflicts(self):
        for c in priority.CIRCUITS:
            for seed in (61253,95917):
                seq=list(priority.stream(seed))
                self.assertNotEqual(list(c.model(seq,True)),list(c.model(seq,False)))

    def test_corrupt_score(self):
        with self.assertRaises(ValueError):
            review.check_scores([dict(truth=0)],[[float('nan'),0.]])


class MoreSources(unittest.TestCase):
    def test_transfer_has_constant_information(self):
        from research.phase_vii.generalization import replication
        rows=replication.build()['test']
        self.assertEqual(len(rows),128)
        for i in range(0,len(rows),4):
            cases=rows[i:i+4]
            self.assertEqual(len({x['source'] for x in cases}),1)
            self.assertEqual(Counter(cases[1]['prompt'].split()),Counter(cases[2]['prompt'].split()))

    def test_priority_order_only(self):
        for course in [priority.curriculum()]:
            for x,y in zip(course['ordered'],course['priority'],strict=True):
                self.assertEqual(x['answer'],y['answer'])
                self.assertEqual(sorted(x['prompt'].split()),sorted(y['prompt'].split()))
        from research.phase_vii.generalization import whole
        train,test,_=whole.data()
        self.assertEqual(len(test['test']),52)
        for x,y in zip(train['ordered'],train['priority'],strict=True):
            self.assertEqual(x['answer'],y['answer'])
            self.assertEqual(sorted(x['prompt'].splitlines()),sorted(y['prompt'].splitlines()))

    def test_mined_overlap(self):
        from research.phase_vii.generalization.mining import select
        def item(fam,dst,sha):
            return dict(sha=sha,family=[fam],solved=[fam],gate=[dst,'full','saved'])
        kept=select([item('queue','data','one'),item('other','data','two'),item('other','word','three')])
        self.assertEqual([x['sha'] for x in kept['parents']],['three'])

    def test_output_injection(self):
        from research.phase_vii.generalization.whole import permitted,HEADER
        self.assertFalse(permitted(HEADER+'\ninitial $finish;\nendmodule'))
        self.assertFalse(permitted(HEADER+'\nassign y=tb.answer;\nendmodule'))
