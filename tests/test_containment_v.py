from collections import Counter
import os
from pathlib import Path
import unittest

from research.phase_iv6.coverage import digest,read
from research.phase_v import containment as c,priority_collision as pc,release

RESULTS = release.DATA/'results'


class ContainmentTests(unittest.TestCase):
    def test_overlaps(self):
        labels = dict(a=(1,1),b=(1,1,1),d=(1,1,2),e=(),f=(1,))
        prompts = dict(x=(0,1,1,1,1,2),y=(1,))
        self.assertEqual(sorted(c.matches(labels,prompts,width=2)),
                         [('a','x'),('b','x'),('d','x'),('f','x'),('f','y')])

    def test_indirect_exposure(self):
        rows = [dict(trial=t,eligibility=t=='a',panel_collision=False,
                     joint=j,collision_group=k) for t,j,k in (
                         ('a','one','A'),('b','one','B'),('c','two','B'),('d','three','C'))]
        link = dict(owners={'c':'other'},readers={'d':'standard'})
        self.assertEqual(c.closure(rows,[link],{'d'})['blocked'],['a'])
        self.assertEqual(c.closure(rows,[],{'d'})['remaining'],['a'])

    def test_controlled_conflict(self):
        jobs = list(pc.examples())
        self.assertEqual(len(jobs),8)
        path = RESULTS/'priority-vcs.jsonl'
        self.assertEqual(digest(path),'7055a667d9a47b4d4d5b148d6b575462bc33116fbbe122d087fdce28abfeafdc')
        for (info,m,rtl),record in zip(jobs,read(path),strict=True):
            self.assertTrue(info.items()<=record.items())
            self.assertEqual(pc.sim.observation(record),info['expect'])
            self.assertTrue(all(record[k+'_exit']==0 and record[k+'_seconds']>0
                                for k in ('compile','run')))
            if os.getenv('PB_IV'):
                out = pc.sim.challenge.simulate(Path(os.environ['PB_IV']),m,rtl)
                self.assertEqual(pc.sim.observation(out),info['expect'])
        bad, = [i for i,m,rtl in jobs if i['expect']['status']=='counterexample']
        self.assertEqual((bad['task'],bad['control'],bad['expect']['index']),
                         ('qualified_edge_both_clear_scoreboard_v1','delivery1',4))

    def test_projection(self):
        report, = read(RESULTS/'containment.jsonl')
        path = RESULTS/'containment-edges.jsonl'
        self.assertEqual(digest(path),report['edges'])
        edges = list(read(path))
        self.assertTrue(c.summarize(edges).items()<=report.items())
        self.assertEqual(report['partition']['whole']['after'],62)
        links = [x for x in edges if set(pc.TRIALS)<=x['owners'].keys() and
                 'standard' in x['readers'].values()]
        self.assertEqual(len(links),1)
        self.assertEqual(links[0]['length'],297)
        self.assertEqual(links[0]['matches'],['text','tokens'])

    def test_observed_rules(self):
        from research.phase_v import observed_rules
        path = RESULTS/'observed-rules.jsonl'
        self.assertEqual(digest(path),'684bbb16f4f72b9ec7e0c488f96529cad5706b4733e8da3e0da9203de94dc1ed')
        rows = list(read(path))
        aligned = observed_rules.matched(rows)
        sensitivity = aligned.pop('leave_one_family_out').values()
        self.assertEqual(aligned,dict(pairs=138,both=1,design_only=3,scaffold_only=33,neither=101))
        self.assertAlmostEqual(min(sensitivity),0.1825,places=4)
        self.assertAlmostEqual(max(sensitivity),0.2632,places=4)
        self.assertEqual(len({x for r in rows for x in r['trials']}),648)
        self.assertEqual(len({(r['initial'],tuple(r['tasks']),r['round'],r['origin'])
                              for r in rows}),324)
        self.assertEqual([(r['pairs'],r['both_checked'],r['all_rounds'],r['changed'])
                          for r in observed_rules.table(rows)],[(186,14,0,0),(138,4,0,0),(138,34,2,0)])
        self.assertEqual(Counter(x for r in rows for x in r['contrast']),{None:91,False:347,True:210})
