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

    def test_polarity_shortcut(self):
        from research.phase_vii.generalization import aliases,splice
        fit,_=aliases.train()
        self.assertEqual([len(set(r['answer'] for r in v)) for v in fit.values()],[64,64])
        self.assertEqual(len(aliases.data()['test']),96)
        naive=splice.shortcut()
        self.assertEqual(naive['test']['exact'],48)
        self.assertEqual(naive['inverted']['exact'],0)
        good='assign in_region = offset < 3;'
        self.assertEqual(splice.assignment('// '+good+'\n'+good,'offset'),good)
        self.assertIsNone(splice.assignment(good+good,'offset'))
        self.assertIsNone(splice.assignment(good,'counter'))

    def test_different_windows_are_visible(self):
        from research.phase_vii.generalization import applied
        for full in (True,False):
            self.assertEqual(len(applied.data(full)['test']),32)
        for seed in (968,7312):
            seq=list(applied.stream(seed))
            for obj,(_,_,lo,sizes,*_) in applied.OBJECTS.items():
                waves={tuple(applied.oracle(obj,n,seq)) for size in sizes for n in (size,size-1,size+1,1)}
                self.assertEqual(len(waves),len({k for n in sizes for k in (1,n-1,n,n+1)}))

    def test_owner_freeze(self):
        from research.phase_vii.generalization import owner_tool,duality,qualification
        src="always @(posedge clk) begin\n  a <= 1'b0;\nend\nalways_comb begin a = b; end"
        self.assertIn("drop_clock",dict(owner_tool.edits(src)))
        self.assertFalse(list(owner_tool.edits(src+"\n"+src)))
        choices=qualification.files('duality-public')
        result=qualification.files('duality-tool')
        self.assertEqual(len(choices),32)
        self.assertEqual(len(duality.data()['test']),48)
        for old,new in zip(choices,result,strict=True):
            self.assertEqual((old['id'],old['selected']),(new['id'],new['source']))

    def test_matched_response(self):
        from research.phase_vii.generalization import response_map as m
        for start in (0,1):
            self.assertEqual(m.classify(start,[0,1]),'rule')
            self.assertEqual(m.classify(start,[1,0]),'reversed')
            self.assertEqual(m.classify(start,[start,start]),'same_as_input')
            self.assertEqual(m.classify(start,[1-start,1-start]),'always_change')
            self.assertEqual(m.classify(start,[0,None]),'unresolved_pair')
        for obj in holdpins.DEVICES:
            self.assertNotEqual(m.traces(obj,0),m.traces(obj,1))

    def test_lint_replay_does_not_recycle_previous_measurement(self):
        from unittest.mock import patch
        from research.phase_vii.generalization import order_probe as probe
        old=dict(sha='a',warnings=[9],positions=[[9,'old']],exit=1,seconds=3)
        current=dict(positions=[[9,'new']],exit=0,seconds=1)
        with patch.object(probe,'lookup',return_value=''),patch.object(probe,'lint',return_value=current):
            row,=probe.replay([old])
            self.assertEqual(row['positions'],current['positions'])
            self.assertEqual(row['exit'],0)
            self.assertEqual(old['positions'],[[9,'old']])
            with self.assertRaises(ValueError):
                list(probe.replay([dict(old,warnings=[7])]))

    def test_matched_loss_windows(self):
        from research.phase_vii.generalization import emphasis,returnrtl
        for row in returnrtl.synthetic()[0]['mixed']:
            t=row['answer']
            m=emphasis.locate(t,list(t))
            self.assertTrue(t[m['body']:].startswith('always @'))
            self.assertIn('&&',t[m['gate']:m['gate']+m['n']])
            self.assertEqual(m['total'],len(t)+1)
        self.assertEqual(len(emphasis.data()['test']),88)

    def test_endpoint_discrimination(self):
        from research.phase_vii.generalization import applied,endpoint_audit
        seq=list(endpoint_audit.pattern())
        self.assertNotEqual(seq[:100],list(applied.stream(968))[:100])
        for key,(_,_,_,sizes,_,_) in applied.OBJECTS.items():
            self.assertEqual(2,len({tuple(applied.oracle(key,n,seq)) for n in sizes}))
