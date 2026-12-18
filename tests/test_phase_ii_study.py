import unittest

from research.phase_ii import study,design


class Study(unittest.TestCase):
    def test_pilot(self):
        rows=study.review(study.ROOT/'pilot')
        self.assertEqual([sum(x[k] for x in rows) for k in
                          ('starts','requests','actions','tests','tokens','submitted','reward',
                           'submitted_untested','repair_opportunity_chain')],
                         [8,79,87,22,348718,8,5,1,0])
        r,=[r for r in rows if r['trial']=='pilot-03-01']
        self.assertTrue(r['restored_public_pass'] and r['regression_observed'])
        self.assertFalse(r['tested_after_change'])
        self.assertEqual(study.paired(rows)['success']['interaction'],-0.5)
        with self.assertRaises(ValueError):
            study.paired(rows[1:])

    def test_attention_to_byte_identity(self):
        row=study.v.read(study.ROOT/'pilot/pilot-03-01.json')
        row['submission']+=' '
        with self.assertRaises(ValueError):
            study.replay(row)

    def test_order(self):
        rows,_=study.load()
        plan=design.blocks(rows)
        self.assertEqual(len(plan),32)
        for batch in range(4):
            self.assertEqual(sorted(r['arm'] for r in plan[8*batch:8*(batch+1)]),list('AABBCCDD'))
        for item in study.buckets(plan,'condition').values():
            self.assertEqual(set(r['arm'] for r in item),set('ABCD'))


class ControlledBlock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=study.review(study.ROOT/'block1')

    def test_counts(self):
        from research.phase_ii.effects import summarize
        x=summarize(self.rows)
        keys='n submitted binary successes null requests tests tokens repairs untested untested_at_cap'
        self.assertEqual([x[k] for k in keys.split()],[32,31,25,12,7,334,115,890953,1,16,12])
        self.assertEqual(study.paired(self.rows)['untested']['tests'],-0.125)
        self.assertEqual(study.paired(self.rows)['success']['tests'],0)

    def test_loop(self):
        from research.phase_ii.counter_review import candidates,fingerprint
        import json
        src=candidates()
        cases=[json.loads(x) for x in (study.ROOT/'counter-review.jsonl').read_text().splitlines()]
        self.assertEqual([x['status'] for x in cases],['simulation_timeout','pass','counterexample'])
        self.assertEqual([x['source'] for x in cases],[fingerprint(src[x['label']]) for x in cases])
        self.assertEqual(cases[-1]['index'],6)
        self.assertEqual(cases[1]['observations'],49152)

    def test_group_omission(self):
        from research.phase_ii.effects import sensitivity
        tagged=[dict(x,group=x['task']) for x in self.rows]
        self.assertIsNone(sensitivity([dict(x,group='single') for x in self.rows]))
        self.assertIn('interaction',sensitivity(tagged)['repair'])

    def test_new_design(self):
        from research.phase_ii.extension import assignment
        r=study.load()[0]
        for name,n in [('block2',16),('spool',8)]:
            slots=assignment(name,r)
            self.assertEqual(n,len(slots))
            for g in study.buckets(slots,'condition').values():
                self.assertCountEqual([x['arm'] for x in g],'ABCD')
