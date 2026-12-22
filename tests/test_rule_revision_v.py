import os
from pathlib import Path
import unittest

from research.phase_v import rule_revision as rev,rule_witness as witness


class RuleRevision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = witness.load('checks')
        cls.summary, = witness.load('summary')
        cls.original = list(rev.consume.authenticated(rev.selection_report.release.DATA/
            'results/observed-rules.jsonl',rev.first_edit.response.OBSERVED))

    def test_full_assignment(self):
        lookup = {x['trial']:x for x in self.cases}
        self.assertEqual(len(lookup),648)
        self.assertEqual(self.summary['root'],rev.pin_report.V.current)
        self.assertEqual(self.summary['checks'],witness.PINS['checks'])
        self.assertEqual(self.summary['first'],rev.selection_report.PINS['first'])
        modified = set()
        pairs = []
        for old in self.original:
            values = []
            for t,w in zip(old['trials'],old['rewards'],strict=True):
                y = lookup.pop(t)['final']['reward']
                if w!=y:
                    self.assertEqual((w,y),(1,0))
                    modified.add(t)
                values.append(y)
            pairs.append(dict(old,rewards=values,both=values==[1,1],
                              both_checked=values==[1,1] and all(old['contrast'])))
        self.assertEqual(lookup,{})
        self.assertEqual(modified,{'handoffs-round1-018','handoffs-round3-006'})
        self.assertEqual(list(rev.original.table(pairs)),self.summary['table'])
        self.assertEqual(rev.original.matched(pairs),self.summary['matched'])
        self.assertEqual([sum(r['both'] for r in rows if r['origin']=='scaffold')
                          for rows in (self.original,pairs)],[34,32])

    def test_signal_does_not_imply_delivery(self):
        rows = list(zip(self.cases,rev.selection_report.data('first'),strict=True))
        for end in ('first','final'):
            for r,x in rows:
                self.assertEqual(r['trial'],x['trial'])
                self.assertEqual(r[end]['source'],x[end]['source'])
            self.assertEqual(sum(x[end]['response']=='own' and r[end]['reward']!=1 for r,x in rows),10)
        for arm in ('design','scaffold'):
            sample = [(a,b) for a,b in zip(rows[::2],rows[1::2],strict=True)
                      if a[1]['origin']==arm and all(p['first_action'] and not p['prior_test']
                                                      for _,p in (a,b))]
            expected = self.summary['paired_before_feedback'][arm]
            self.assertEqual(len(sample),expected['pairs'])
            for end in ('first','final'):
                self.assertEqual(sum(x[0][end]['reward']==y[0][end]['reward']==1 for x,y in sample),
                                 expected[end+'_full'])
        self.assertEqual(self.summary['ladder']['distinct'],432)

    def test_industrial_runs_are_intermediate_edits(self):
        vcs = witness.load('vcs')
        sources = {r['trial']:r for r in self.cases}
        for item in vcs:
            case = sources[item['trial']]
            self.assertEqual(item['delivery'],case['first']['source'])
            self.assertNotEqual(item['delivery'],case['final']['source'])
        self.assertEqual(witness.totals(vcs)['trial_bound'],400)
        with self.assertRaises(ValueError):
            witness.totals(vcs[:-1])
        with self.assertRaises(ValueError):
            witness.totals([vcs[0],vcs[0],*vcs[2:]])

    @unittest.skipUnless(os.environ.get('PB_IV'),'requires simulator')
    def test_independent_replay(self):
        rows = list(rev.consume.authenticated(witness.DATA/'industry.jsonl',
                'bb8c27d200a983e919d5c70db3f2fa7e70c33e24283acc11d1744fa3ef172b25'))
        self.assertEqual(rows,[witness.verify(Path(os.environ['PB_IV']))])


if __name__=='__main__':
    unittest.main()
