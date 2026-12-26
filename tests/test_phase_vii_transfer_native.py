import unittest

from research.phase_vii.generalization import native, masked_range


class HistoricalPredicates(unittest.TestCase):
    def test_identity(self):
        test=native.data()['test']
        self.assertEqual(len(test),36)
        self.assertEqual(len({t['starter'] for t in test}),18)
        self.assertEqual(len({t['group'] for t in test}),5)
        for a,b in zip(test[::2],test[1::2],strict=True):
            self.assertEqual(a['starter'],b['starter'])
            self.assertNotEqual(a['prompt'],b['prompt'])

    def test_edit_boundary(self):
        row,params=next(native.tasks())
        template,x,*_=params
        self.assertEqual(native.evaluate('extra '+template,*params)['category'],'out_of_scope')
        for expr in (x+'; endmodule',x+' && secret','\nfile(0)',x+' + other'):
            text=template.replace(native.MARK,expr)
            self.assertEqual(native.evaluate(text,*params)['category'],'invalid')

    def test_nonvacuity(self):
        proof=list(masked_range.cases())
        self.assertEqual(len(proof),16)
        self.assertEqual(sum(not r['proven'] for r,_ in proof),4)
        self.assertEqual(len({r['source'] for r,_ in proof}),8)

    def test_training_answers(self):
        from research.phase_vii.generalization import inline,returnrtl
        panel=inline.training()[0]
        self.assertEqual(len(panel['mixed']),64)
        self.assertEqual([x['answer'] for x in panel['mixed']],[x['answer'] for x in panel['explicit']])
        for group in panel.values():
            self.assertEqual(len({x['prompt'] for x in group}),64)
        self.assertEqual(sum(x!=y for x,y in zip(panel['mixed'],panel['explicit'],strict=True)),32)
        self.assertNotEqual(panel['mixed'],returnrtl.synthetic()[0]['mixed'])

    def test_new_prefixes(self):
        from research.phase_vii.generalization import compound
        t=compound.data()['test']
        for obj in compound.BLOCKS:
            twins=[r for r in t if r['id'].startswith(obj+'/') and r['id'].endswith('/3')]
            self.assertEqual(len(twins),2)
            self.assertEqual(twins[0]['starter'],twins[1]['starter'])
            self.assertNotEqual(compound.expected(obj,0,54459),compound.expected(obj,1,54459))
        samples=[(1,0)]+[(0,32768+int(k==34)) for k in range(35)]
        seq=list(compound.predict('readback',0,samples))
        self.assertEqual([z>>14 for z in seq[-6:]],[1,1,1,1,1,3])

    def test_matched_damage(self):
        from research.phase_vii.generalization import coupled
        from collections import Counter
        fit=coupled.training()[0]
        self.assertEqual([r['answer'] for r in fit['single']],[r['answer'] for r in fit['together']])
        counts={arm:Counter(r['prompt'].count(' == ') for r in rows) for arm,rows in fit.items()}
        self.assertEqual(counts,dict(single={1:64},together={0:32,2:32}))

    def test_weighting_and_missing(self):
        from research.phase_vii.generalization.paired_sites import pair
        rows=[dict(id=n,group=k) for n,k in enumerate('aab')]
        a={0:0,1:0,2:1}
        b={0:1,1:1,2:0}
        d=pair(rows,a,b)
        self.assertEqual((d['left'],d['right'],d['macro'],d['omit_one']),(1,2,0,[-1,1]))
        with self.assertRaises(ValueError):
            pair(rows,a,{0:1,2:1})

    def test_frozen_panels(self):
        from research.phase_vii.generalization import scale
        rows=scale.data()['test']
        self.assertEqual(len(rows),100)
        self.assertEqual(len({t['id'] for t in rows}),100)
        with self.assertRaises(ValueError):
            scale.grade([dict(id='spliced')])

    def test_batch_edit_never_chooses(self):
        from research.phase_vii.generalization import double_review as review
        src=review.c.source('readback',0)
        self.assertEqual(review.extract('readback',0,3,src),src)
        self.assertIsNone(review.extract('readback',0,3,src+src))
        self.assertIsNone(review.extract('readback',0,3,src.replace('sum_enable','masked')))
