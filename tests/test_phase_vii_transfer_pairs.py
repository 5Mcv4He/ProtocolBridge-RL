import unittest
from research.phase_vii.generalization import (
    encoding, bounds, wiring, returnrtl, qualification, portability,
)


class TransferPairs(unittest.TestCase):
    def test_wiring_pairing(self):
        train, test, sources, _ = wiring.dataset()
        labels = [v["answer"] for v in train["paired"]]
        self.assertEqual(len(labels),80)
        for arm in ("toggle","copy"):
            self.assertEqual([v["answer"] for v in train[arm]], labels)
        self.assertEqual(len({v["prompt"] for v in test["test"]}),48)
        for row in test["test"]:
            _,c,start,target,name=sources[row['id']]
            self.assertEqual(wiring.invert(wiring.invert(start,name),name), start)
            self.assertEqual(target==start,row["start"]==row["desired"])
        with self.assertRaises(ValueError):
            wiring.invert("module target(input a); assign y=a && a; endmodule","a")

    def test_width_and_delivery(self):
        gates=bounds.data()["test"]
        full,files=returnrtl.data()
        self.assertEqual(len(set(r["prompt"] for r in gates)),63)
        self.assertEqual(len(full["test"]),56)
        for r in full['test']:
            if r['mode']!='clean':
                peer,=[t for t in gates if t['id']==r['id']]
                self.assertEqual(r['starter'],peer['starter'])
        train,_=returnrtl.synthetic()
        self.assertEqual(len({r['answer'] for r in train['copy']}),64)
        self.assertEqual([r['answer'] for r in train['mixed']],[r['answer'] for r in train['explicit']])

    def test_independent_views(self):
        panels={s:qualification.files(s+'-panel') for s in ('twin','other')}
        panel,mapping=encoding.data(panels)
        self.assertEqual(len(mapping),340)
        for group in panel['test'].values():
            self.assertEqual(len(group),68)
            self.assertEqual(sum(len(mapping[t['text']]) for t in group),424)

    def test_port_reconstruction(self):
        unit,p=portability.ports("module dut(input clk,rst, input [3:0] a,b, output logic v);")
        self.assertEqual(p.inputs,[(1,'rst'),(4,'a'),(4,'b')])
        self.assertEqual(p.outputs,[(1,'v')])
        with self.assertRaises(ValueError):
            portability.ports("module x(input clk, rst, inout p);")

    def test_unary_operators(self):
        from research.phase_vii.generalization import polarity
        self.assertEqual(polarity.kind('~x & !y','x & y'),'deletion')
        self.assertEqual(polarity.kind('x & y','~x & !y'),'insertion')
        self.assertEqual(polarity.kind('x!=y','x=y'),'other')
        self.assertEqual(polarity.kind('x | !y','!x | y'),'other')
        self.assertEqual(polarity.kind('!x','!x'),'copied')

    def test_holdout_factorial(self):
        from research.phase_vii.generalization import holdpins
        panel=holdpins.data()['test']
        self.assertEqual(len(panel),32)
        self.assertEqual(len(set(x['object'] for x in panel)),4)
        for name in holdpins.DEVICES:
            for negative in (0,1):
                a,b=[holdpins.body(name,negative,t) for t in (0,1)]
                self.assertNotEqual(a,b)
                self.assertEqual(len(a.replace('!','')),len(b.replace('!','')))

    def test_binary_feedback_cases(self):
        from research.phase_vii.generalization import loop_scan
        data=qualification.files('loop-scan')
        bad=[r for r in data if r['original']=='inconclusive']
        self.assertCountEqual([(r['last'],r['edges']) for r in bad],[('01',4),('10',3),('10',7)])
        rows=qualification.files('loop-vcs')
        self.assertEqual(loop_scan.compare(rows,False)['unique_prefix'],2)
        with self.assertRaises(ValueError):
            loop_scan.compare(rows[:-1],False)
