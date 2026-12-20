from unittest import TestCase
from research.phase_iv6 import baseline, regrade
from research.phase_iv6.coverage import ROOT,read,digest


class FullPanel(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ROOT/'windows'
        cls.docs = [r for _,rows,_ in baseline.collect(
            cls.root,cls.root/'complete.jsonl',regrade.INDEX) for r in rows]
        cls.stats = baseline.report(cls.docs)

    def test_denominators(self):
        self.assertEqual(len(self.docs),315)
        self.assertEqual(len({x['trial'] for x in self.docs}),315)
        for group,n,submitted,positive,negative in [('standard',135,123,49,72),('quick',35,31,11,20)]:
            view = self.stats[group]
            self.assertTrue(view['complete'])
            obs = view['observations']
            totals = obs['totals']
            self.assertEqual([totals[k] for k in ('records','submitted','success','failed')],
                             [n,submitted,positive,negative])
            self.assertEqual(obs['repetition']['starts'],{5:n//5})
        self.assertEqual(self.stats['total']['tokens'],9273410)

    def test_fresh_verdicts(self):
        path = self.root/'grades.jsonl'
        self.assertEqual(digest(path),'096bccf2280a4c3270faaa3eec726ad74d98ac2727ca1a52437205cb3a8b575e')
        expected = [r for r in self.docs if r['submitted']]
        self.assertEqual(len(expected),294)
        for r,y in zip(expected,read(path),strict=True):
            for k in ('trial','config','source','reward','category'):
                self.assertEqual(r[k],y[k])
