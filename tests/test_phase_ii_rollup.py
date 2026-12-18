import unittest
from research.phase_ii import focus, hold, rollup


class GroupedEffects(unittest.TestCase):
    def test_field_brief(self):
        slots=focus.slots()
        self.assertEqual(len(slots),8)
        self.assertEqual([r['condition'] for r in slots[:4]],
                         [r['condition'] for r in reversed(slots[4:])])
        self.assertEqual(len({r['condition'] for r in slots}),4)
        older=dict((r['condition'],f) for r,f in hold.inventory())
        for r,f in focus.inventory():
            if r.get('localized'):
                self.assertTrue(f['spec.md'].endswith(focus.SCOPE))
                self.assertNotIn(r['condition'],older)
            else:
                self.assertEqual(older[r['condition']],f)
            target=hold.boundary(f['spec.md'])
            self.assertEqual(hold.mismatches(target,hold.parse(f['spec.md'],f['constraints.json'],False)),
                             ['y.min','z.min'])

    def test_pair_before_averaging(self):
        # Second object has three sessions per arm. It must not get triple weight.
        rows=[dict(group=g,condition=g,arm=a,limits=dict(tests=2+2*int(a in 'BD')),
                   submitted=True,submitted_untested=False,repair_opportunity_chain=False,
                   reward=int((a in 'BD')==bool(g)),grade_seconds=2,tokens=2)
              for g in (0,1) for a in 'ABCD' for _ in range(1+2*g)]
        result=rollup.contrast(rows)
        self.assertEqual(result['equal_condition']['success']['tests'],0)
        self.assertEqual(result['sensitivity']['success']['tests']['omit_range'],[-1,1])
        self.assertIsNone(rollup.resample(rows[:4]))
        with self.assertRaises(ValueError):
            rollup.contrast(rows[:-1])
        with self.assertRaises(ValueError):
            rollup.report(['hold','hold'])

    def test_repeat(self):
        from research.phase_ii import repeat
        report=repeat.analyze()
        self.assertEqual((report['variation'],report['null_present']),(5,4))
        self.assertEqual((report['follow']['successes'],report['follow']['repairs']),(16,8))

    def test_distance(self):
        from research.phase_ii import distance
        push=[1,9,0]
        exchange=[3,11,9]
        bad=[3,11,10]
        self.assertEqual(distance.distance([push]*5+[exchange],5),0)
        self.assertEqual(distance.distance([push]*5+[bad],5),1)
        self.assertEqual(distance.distance([push]*6+[bad],5),2)
        self.assertEqual(distance.distance([push]*3+[exchange],5),2)
        self.assertEqual(distance.distance([bad]+[push]*5+[exchange],5),1)
        self.assertEqual(distance.report('block1')['deletable'],3)
        self.assertEqual(distance.report('repeat')['deletable'],5)

    def test_trim_gate(self):
        import json
        from research.phase_ii import coverage, distance, trim
        from research.phase_ii.audit import fingerprint
        sources={r['trial']:doc for r,doc in distance.sources('block1')}
        controls=coverage.read('trim-controls')
        self.assertEqual(len(controls),16)
        self.assertEqual({(r['origin'],r['case'],r['evaluation_role']) for r in controls},
                         {(t,k,j) for t in sources for k in ['tests.json','reference']
                          for j in ['public','terminal']})
        for r in controls:
            doc=sources[r['origin']]
            good=r['case']=='reference'
            text=json.dumps(trim.witness(doc)) if good else doc['submission']
            self.assertEqual(r['source_sha256'],fingerprint(text))
            self.assertEqual(r['checked'],6*len(json.loads(text)))
            self.assertEqual((r['compile_exit'],r['simulation_exit'],r['reward']),(0,0,int(good)))
