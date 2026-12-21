"""Recompute study claims from released tables without model dependencies."""
from pathlib import Path
import unittest
from research.phase_t1.recompute import read,summarize


TABLES=Path(__file__).resolve().parents[1]/'experiments'/'phase-t1'


class ReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stats=summarize(TABLES)

    def test_training(self):
        fits=[x for x in read(TABLES,'training') if x['run']!='m0v2-replica']
        self.assertEqual(len(fits),80)
        self.assertEqual([sum(int(r[k]) for r in fits) for k in ('steps','nonzero','tokens','answers')],
                         [8832,8832,3267690,542908])
        self.assertEqual(sum(bool(int(r['offset'])) for r in fits),2)

    def test_evaluation(self):
        panels=self.stats['panels']
        self.assertEqual(sum(len(p) for p in panels.values()),290)
        self.assertEqual(sum(int(r['n']) for r in read(TABLES,'evaluation')),29542)
        for k,runs,n in [('final',58,208),('blocked',30,124),('native',16,48)]:
            self.assertEqual(len(panels[k]),runs)
            for x in panels[k].values():
                self.assertEqual(x['overall']['n'],n)
                self.assertEqual(x['overall']['memorized_input'],0)
        self.assertTrue(all(x['cross']['correct']==0 for x in panels['blocked'].values()))

    def test_figure(self):
        for arm,expect in [('canonical',[(53,0),(50,1),(57,1)]),('neutral',[(22,19),(21,8),(28,13)])]:
            for seed,(original,shared) in enumerate(expect,21):
                r=self.stats['matched'][f'r2-{arm}-{seed}']['known_objects']
                self.assertEqual((r['n'],r['original'],r['shared']),(60,original,shared))
                self.assertEqual(r['gained']-r['lost'],shared-original)

    def test_online(self):
        for key,steps,correct,wrong,invalid in [('observe',0,524,145,99),('strict',56,558,120,90),
                                                ('dense',72,570,120,78),('mean',58,568,125,75)]:
            x=self.stats['online']['o1-'+key]
            t=x['totals']
            self.assertEqual((x['draws'],x['updates'],t['pass'],t['wrong'],t['null']),
                             (768,steps,correct,wrong,invalid))
