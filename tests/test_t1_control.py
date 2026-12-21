"""T1 logic and accounting regressions. No trained policy or external tools needed."""
import unittest
from research.phase_t1.contracts import CATALOG,expr
from research.phase_t1.verify import emulate,oracle,grade,parse
from task_families.lin_service.logic import Invalid


class FiniteControl(unittest.TestCase):
    def test_full_interfaces(self):
        all_rules=set()
        for name,(pins,out,*_) in CATALOG.items():
            for index in range(32):
                text='assign '+out+' = '+expr(name,index)+';'
                got=emulate(name,text)
                self.assertEqual(got,oracle(name,index))
                self.assertIn(0,got)
                self.assertIn(1,got)
                all_rules.add((pins,got))
        self.assertEqual(len(all_rules),320)

    def test_parse_fails_closed(self):
        for text in ['','assign accept = push; // ok','assign accept = push ^~ pop;',
                     'assign accept = accept;', 'assign accept = 1;', 'assign accept = 1\'b1;',
                     'assign accept = ~~push;', 'assign accept = full; initial $finish;',
                     'assign accept = push; assign accept = pop;', 'assign accept = ~^push;']:
            with self.assertRaises(Invalid):
                parse('fifo',text)

    def test_release_and_regression(self):
        row=dict(object='fifo',index=1,initial='assign accept = push & ~full;')
        result=grade(row,'assign accept = push;')
        self.assertEqual(result['reward'],0)
        self.assertEqual((result['original'],result['eliminated'],result['new_errors']),(16,16,16))
        self.assertEqual(result['boundary_errors'],0)
        bad=grade(row,'')
        self.assertIsNone(bad['reward'])
        self.assertIsNone(bad['compiled'])
        self.assertFalse(bad['executable'])
        good=grade(row,'assign accept = push & (~full | pop);')
        self.assertEqual((good['reward'],good['eliminated'],good['errors']),(1,16,0))

    def test_priority(self):
        pins=[1,1,1,0,1,0,0]
        key=int(''.join(map(str,pins)),2)
        self.assertEqual(oracle('irq',0)[key],1)
        self.assertEqual(oracle('irq',1)[key],0)
        self.assertEqual(oracle('irq',16)[key+1],0)


if __name__=='__main__':
    unittest.main()
