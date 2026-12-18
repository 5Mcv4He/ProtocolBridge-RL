from unittest import TestCase
from research.phase_iv import portfolios as panels,effort


class Production(TestCase):
    def test_reused_build(self):
        self.assertEqual(effort.builds([('1'*64,3,1),('1'*64,3,2)]),
                         dict(builds=1,runs=2,compile_s=3,run_s=3))
        with self.assertRaises(ValueError):
            effort.builds([('1'*64,3,1),('1'*64,2,1)])

    def test_controls(self):
        data = effort.audit()
        self.assertEqual(data['probes']['builds'],11)
        self.assertEqual(data['probes']['runs'],20)
        self.assertEqual(data['vcs_hdl']['runs'],90)
        self.assertEqual(data['open_hdl']['runs'],1020)
        self.assertEqual(data['patterns']['industrial']['runs'],40)

    def test_sampling(self):
        data = panels.evaluate(['stereo','scan'])
        rows = data['all_sources']
        self.assertEqual(rows['union']['launches'],249)
        self.assertEqual(rows['union']['tokens'],1567278+3775220)
        self.assertEqual(rows['union']['candidate'],195)
        self.assertEqual(rows['low_tokens']['launches'],108)
        self.assertEqual(rows['low_tokens']['candidate'],98)
        self.assertEqual(rows['recovery']['repair'],26)
        self.assertEqual(data['omit_one']['scan'],data['sources']['stereo'])
        with self.assertRaises(ValueError):
            panels.evaluate(['scan','scan'])

    def test_three_series(self):
        public = panels.budget.v.read(panels.budget.ROOT/'portfolios.json')
        report = panels.evaluate(['stereo','scan','pixel'])
        self.assertEqual(report,public)
        unique = report['all_sources']['union']
        self.assertEqual((unique['launches'],unique['contracts'],unique['repair']),(357,28,66))
