"""Cross-check counterfactual tasks and probe boundaries without loading model weights."""
import unittest
from research.phase_vii.generalization import assembly,contracts,interaction,language,robustness,whole
from research.phase_vii.generalization.holdout import REPORT


class TransferAudit(unittest.TestCase):
    def test_family_denomination(self):
        def stat(a,b,c):
            return dict(n=12,success=a+b+c,by_object=dict(a=a,b=b,c=c))
        r=robustness.contrast([(stat(0,0,0),stat(4,4,0))],dict(a='A',b='A',c='B'),4)
        self.assertAlmostEqual(r['design_mean'],2/3)
        self.assertEqual(r['family_mean'],.5)
        self.assertEqual(r['leave_one'],[0,1])
        self.assertEqual(r['sign_tail'],1)

    def test_probe_abstention(self):
        p=dict(hit=dict(read=[1,0],sample=0,edge=29),miss=dict(read=[1,1],sample=1,edge=13))
        for swap in (0,1):
            for order in (0,1):
                report=dict(code=('0','1'),swap=swap,order=order)
                self.assertIn('Test 0029',interaction.measurement(p,report,order))
                self.assertNotIn('Test 0029',interaction.measurement(p,report,1-order))
                self.assertIn('A=1 B=1',interaction.measurement(p,report,1-order))

    def test_prose_targets(self):
        original=whole.data()[0]['priority']
        augmented,test=language.data()
        changed=augmented['language']
        self.assertEqual([r['answer'] for r in original],[r['answer'] for r in changed])
        self.assertGreater(sum(x!=y for x,y in zip(original,changed)),0)
        self.assertEqual(len(set(r['prompt'] for r in test['test'])),48)

    def test_block_boundaries(self):
        self.assertIsNone(contracts.split('a\nb\nc','z\nb\ny'))
        self.assertIsNone(contracts.split('a\nb','a\nb\nc'))
        self.assertEqual(contracts.split('a\nb','a\nc'),('a\n/* MISSING */',['b','c']))

    def test_distinct_architecture(self):
        train,test=assembly.data()
        self.assertEqual([r['answer'] for r in train['bare']],[r['answer'] for r in train['frame']])
        self.assertEqual(len({r['answer'] for r in train['frame']}),40)
        self.assertEqual(len({r['object'] for r in test['test']}),12)
        self.assertTrue(all('// supply assignment' in r['prompt'] for r in train['frame']))
        self.assertTrue(all(r['answer'] not in r['prompt'] for r in train['frame']))

    def test_summary_scoped_tampering(self):
        from research.phase_vii.generalization import follow
        import gzip,json
        rows=list(map(json.loads,gzip.open(REPORT/'prio.ndjson.gz')))
        follow.check_schedule('prio',rows)
        rows[-1]['result']['plan']['max_tokens']+=1
        with self.assertRaises(ValueError):
            follow.check_schedule('prio',rows)

    def test_rare_overflow(self):
        from research.phase_vii.generalization.novel import oracle
        for n in (1,254,255,256,257,512):
            seq=[(1,1)]+[(0,1)]*n+[(0,0),(0,0)]
            traces=[list(oracle('pulse_span',seq,i)) for i in (0,1)]
            self.assertEqual(traces[0][-2:],[min(n,255)]*2)
            self.assertEqual(traces[1][-2:],[n%256]*2)
            self.assertEqual(traces[0]==traces[1],n<=255)

    def test_probe_swap(self):
        from research.phase_vii.generalization.novel import oracle
        simultaneous=[(1,0),(0,0x512),(0,0x400)]
        self.assertEqual(list(oracle('capture_bank',simultaneous,0)),[0,0,18])
        self.assertEqual(list(oracle('capture_bank',simultaneous,1)),[0,18,18])

    def test_historical_duplication(self):
        import gzip,json
        from research.phase_vii.generalization import distance,gating
        control,=map(json.loads,gzip.open(REPORT/'mask-control.ndjson.gz'))
        parents=control['mine']['parents']
        train,test=distance.data(parents)
        self.assertEqual(len({t['prompt'] for t in test['test']}),166)
        self.assertEqual([r['answer'] for r in train['context']],
                         [r['answer'] for r in gating.train(parents)['exposure']])

    def test_syntax_search(self):
        from research.phase_vii.generalization.search import choose,faults
        s="assign y = !rst && a && (b == 1'b1);"
        v=set(faults(s))
        self.assertIn(s.replace('!rst','rst'),v)
        self.assertNotIn(s.replace("1'b1","1'!b1"),v)
        self.assertEqual(len(v),5)
        scores={'x':dict(mismatches=1,status='measured',success=True),
                'y':dict(mismatches=0,status='measured',success=False),
                'z':dict(status='compile',success=True)}
        self.assertEqual(choose(scores,scores),'y')
        self.assertIsNone(choose(scores,['z']))

    def test_unassisted_scope(self):
        from research.phase_vii.generalization import search,paired
        row=paired.pairs()['test'][0]
        a=search.pools(row,[])
        self.assertFalse(a['raw'] or a['splice'])
        self.assertTrue(a['search'])
        modified=dict(row,prompt=row['prompt'].replace('assign put =','assign put = !',1))
        with self.assertRaises(ValueError):
            search.initial(modified)

    def test_return_contract(self):
        from research.phase_vii.generalization.wait_audit import frame
        for mode,n in [('short',7),('padded',40)]:
            values=list(frame(mode,2))
            self.assertEqual(len(values),n)
            self.assertEqual(values[-1][1],6<<32)
            self.assertEqual(list(frame(mode,2,'cancel'))[-1][1],0)
            for j in (1,3,n-2):
                self.assertEqual(list(frame(mode,2,j))[-1][1],5<<32)
            self.assertEqual(list(frame(mode,1,'parity'))[-1][1],5<<32)

    def test_real_parity_intervention(self):
        import json,gzip
        row,=map(json.loads,gzip.open(REPORT/'parity.ndjson.gz'))
        v=row['interventions']
        self.assertEqual(v['original']['bad_bits'],[29,30,31])
        self.assertEqual(v['through_34']['bad_bits'],[30,31])
        self.assertGreater(v['original']['bad'],v['through_34']['bad'])
        self.assertLess(v['through_34']['original_grids'][0],v['original']['original_grids'][0])
        self.assertEqual(v['through_36']['bad'],0)
        self.assertEqual(v['through_36']['original_grids'],[1,1,1])

    def test_confirmed_gate_overlap(self):
        import gzip,json
        from research.phase_vii.generalization import gating
        base=gating.exercise()['test']
        seen=[r for r in base if r['mode']=='slice' and r['defect']=='unguarded']
        self.assertEqual(len(seen),12)
        self.assertEqual(len({r['prompt'] for r in seen}),11)
        for doc in map(json.loads,gzip.open(REPORT/'mask.ndjson.gz')):
            grade={x['id']:x['passed'] for x in doc['grade']['rows']}
            self.assertEqual(grade['spmi/unguarded/slice'],grade['lin_service/unguarded/slice'])

    def test_interval_exposure(self):
        from research.phase_vii.generalization import interval
        training=interval.train()
        avoided={(l,h) for _,l,h in interval.CASES}
        self.assertFalse({tuple(x['bounds']) for x in training['explicit']} & avoided)
        self.assertEqual([x['answer'] for x in training['explicit']],
                         [x['answer'] for x in training['mixed']])
        self.assertEqual(len(interval.tasks()['test']),100)
        for t in training['mixed']:
            tokens=t['answer'].split()
            self.assertTrue(interval.admissible(t['answer'],tokens[3],tokens[1]))
        self.assertFalse(interval.admissible('assign g = clk;','x','g'))

    def test_underscored_policy(self):
        from research.phase_vii.generalization.policy_v2 import admitted
        self.assertTrue(admitted("assign drop_word = finish && !fault && full && !take;"))
        self.assertTrue(admitted("assign pwdata = pwrite ? word_q : 0;\nassign pstrb = pwrite ? mask : 0;"))
        for bad in ['endmodule','assign a = $readmemb("x");','initial begin','assign a = tb.hidden;']:
            self.assertFalse(admitted(bad))

    def test_submission_replay(self):
        from research.phase_vii.generalization.review import report
        item=report(['block'])['block']['models']
        self.assertEqual(sum(d['rescued'] for d in item['changes'].values()),78)
        self.assertEqual([x['new'] for x in item['checks']],[{'pass':140},{'transition_mismatch':140}])
        self.assertEqual(sum(x['free']['success'] for x in item['current'].values()),0)

    def test_repeated_measurement_pair(self):
        from research.phase_vii.generalization import binding
        import gzip,json
        with gzip.open(REPORT/'block-control.ndjson.gz') as stream:
            train,test=binding.data(json.load(stream))
        self.assertEqual(len(test['test']),180)
        self.assertEqual([r['answer'] for r in train['masked']],[r['answer'] for r in train['compact']])
