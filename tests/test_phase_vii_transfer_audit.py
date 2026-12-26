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
