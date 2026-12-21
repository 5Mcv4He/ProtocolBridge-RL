from itertools import product
import unittest

from research.phase_v import semantics as s,policy_audit as audit
from task_families.lin_service import logic


class SemanticsTests(unittest.TestCase):
    def test_connected_groups(self):
        rows = [dict(p=i,t=j) for i,j in [(1,2),(3,4),(1,4),(7,3)]]
        self.assertEqual(sorted(map(len,s.groups(rows,('p','t')))),[1,3])
        def record(tag):
            return dict({field:tag for field in ('normalized','problem','target','input','prompt','label',
                'text_label','partition','initial','joint','source','behavior','template')},parents=[])
        pair = [record('a'),record('b')]
        s.isolate(pair,True)
        for field in ('prompt','label','problem','normalized','target','text_label','input'):
            with self.assertRaises(ValueError):
                s.isolate([pair[0],dict(pair[1],**{field:'a'})])
        with self.assertRaises(ValueError):
            s.isolate([dict(x,parents=['p']) for x in pair])
        with self.assertRaises(ValueError):
            s.isolate([pair[0],dict(pair[1],parents=['a'])])
        with self.assertRaises(ValueError):
            s.isolate([dict(x,joint='common') for x in pair],True)

    def test_final_newline_and_prompt_boundary(self):
        def encode(messages):
            return list((''.join(x['content'] for x in messages)).encode())
        a,b = [audit.messages('local','dut','draft',x) for x in ('foo','foo\n')]
        self.assertEqual(s.encoded(a,encode),s.encoded(b,encode))
        with self.assertRaises(ValueError):
            s.encoded(a,lambda ms:[len(ms)])

    def test_difference_sets(self):
        space = s.Space(('a','b'),('c',),tuple(product(range(2),repeat=2)))
        solve = lambda text:space.run(logic.parse(text,space.inputs,space.outputs))
        goal = solve(b'assign c = a & b;')
        before = solve(b'assign c = a;')
        after = solve(b'assign c = b;')
        self.assertEqual(space.signature(goal),space.signature(solve(b'assign c = ~(~b | ~a);')))
        result = space.diagnose(goal,before,after)
        self.assertEqual((result['fixed'],result['regressed'],result['preserved']),([2],[1],2))
        self.assertEqual(result['fraction'],.75)
        with self.assertRaises(ValueError):
            space.pack([(1,)])
        with self.assertRaises(ValueError):
            space.signature((16,))

    def test_real_oracles(self):
        signatures = set()
        for name in (*audit.AUDIO,*audit.SERVICE):
            space,want = audit.oracle(name)
            signatures.add(space.signature(want))
            self.assertIsNone(audit.evaluate(name,'invalid'))
        self.assertEqual(len(signatures),18)
