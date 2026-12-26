import unittest
from research.phase_vii.generalization import localize,holdpins,pin_replay
from research.phase_vi.assets import pin


class SignalTransfer(unittest.TestCase):
    def test_simple_warnings(self):
        self.assertEqual(localize.lexical('if (a == b) z = 0;', True),'z')
        self.assertEqual(localize.lexical('assign a = b; always_comb begin v = a; a = w; end'),'a')
        self.assertEqual(localize.lexical('always_comb begin a = w; v = a; a = x; end'),'NONE')
        for arm,rows in localize.train().items():
            self.assertTrue(all(localize.lexical(t['prompt'].split('\n',1)[1])==t['answer'] for t in rows),arm)

    def test_independent_roles(self):
        seq=list(holdpins.stimulus(579403))
        for obj in holdpins.DEVICES:
            self.assertNotEqual(list(holdpins.oracle(obj,seq,0)),list(holdpins.oracle(obj,seq,1)))
        tests=holdpins.data()['test']
        def fake(t):
            src=holdpins.body(t['object'],t['inv'],t['start'])
            return dict(id=t['id'],text=src)
        answers=list(map(fake,tests))
        rows=[dict(id=r['id'],source=pin(r['text']),same=True,exact=False,passed=False,
                   category='mismatch') for r in answers]
        run=dict(run='dummy',result=dict(rows=answers),grade=dict(rows=rows))
        self.assertEqual(len(list(pin_replay.selected('holdpins',lambda k:[run]))),8)
        rows[0]['source']='changed'
        with self.assertRaises(ValueError):
            list(pin_replay.selected('holdpins',lambda k:[run]))

    def test_surgical_edit(self):
        from research.phase_vii.generalization import returnrtl
        for k,(_,_,draft,fixed) in returnrtl.data()[1].items():
            self.assertTrue(returnrtl.extracted(draft,fixed))
            self.assertIsNone(returnrtl.extracted(draft, fixed+'\n// extra'))
            self.assertIsNone(returnrtl.extracted(draft, fixed.replace('assign in_region',
                                'assign extra = 0; assign in_region')))
