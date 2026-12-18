from unittest import TestCase
from research.phase_iii import active_inputs as active, active_study, representation_controls as controls
from research.phase_iii import logic_pair as lp,logic_study, reduction


class Representations(TestCase):
    def test_pin_grammar(self):
        c = next(c for c in active.w.catalog() if c.goal!='both')
        self.assertEqual(active.bijection(c),2**(len(c.cell.pins)-1))
        for raw in (b'[["reset"]]',b'[["launch","launch"]]',b'[[1]]',b'{}',b'[[],[]]'):
            self.assertIsNone(active.parse(c,raw))
        self.assertEqual(active.parse(c,b'[[]]'),['0'*len(c.cell.pins)])

    def test_replay(self):
        results = active_study.compare(list(active_study.audit(lp.receiver.ROOT/'active-study')))
        self.assertEqual([(results['all'][k]['valid'],results['all'][k]['success']) for k in 'AN'],
                         [(25,12),(34,11)])
        self.assertEqual(controls.verify('active')['simulated'],318)
        self.assertEqual(controls.verify('logic')['simulated'],108)

    def test_logic_domain(self):
        self.assertEqual(len(list(lp.allocation())),72)
        c = lp.cells.generate.Cell('drop')
        for text in ('assign decision = $time;', 'assign decision = x;',
                     'assign decision = launch; initial $finish;', 'assign decision = 2;'):
            self.assertIsNone(logic_study.wrong(c,'S',text))
        for key,raw in lp.cells.controls.examples(c):
            name = lp.named.encode(c,raw).decode()
            rtl = lp.sv.convert(c,raw)
            self.assertEqual(logic_study.wrong(c,'N',name),logic_study.wrong(c,'S',rtl))

    def test_failure_selection(self):
        seeds = list(reduction.seeds().values())
        self.assertEqual((len(seeds),sum(r['any_reducible'] for r in seeds),
                          sum(bool(r['reducible']) for r in seeds),
                          sum(r['action']==0 for r in seeds)),(20,19,17,14))
