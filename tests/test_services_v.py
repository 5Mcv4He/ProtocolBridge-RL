import unittest
from research.phase_v.services import GATE,design
from task_families.clocked_services.score import predict


class PeripheralTests(unittest.TestCase):
    def test_uart_replacement(self):
        for mode in design.MODES[design.UART]:
            c = design.Service(design.UART,mode,False)
            data = [(1,0,1,7,1),(0,0,1,1,0),(0,0,1,2,1),(0,0,1,4,0)]
            n = 11 if mode=='eight_e_one' else 10
            data += [(0,0,0,0,1)]*(n+4)+[(0,1,1,0,1)]
            result = list(predict(c,data))
            self.assertEqual(result[2:4],[(1,1,1,0,1),(0,0,1,1,0)])
            self.assertEqual([r[-1] for r in result[4:4+n]],
                             [0,1]+[0]*7+([1] if n==11 else [])+[1])
            self.assertEqual(result[4+n],(0,1,1,0,1))
            self.assertEqual([r[-1] for r in result[5+n:-1]],[0,0,1])
            self.assertEqual(result[-1],(0,0,0,0,1))

    def test_register_commit(self):
        for mode in design.MODES[design.BUS]:
            c = design.Service(design.BUS,mode,False)
            setup = (0,1,0,1,2,1,0xfe12,2)
            wait = (0,1,1,0,0,0,0,0)
            done = (0,1,1,1,1,0,0,1)
            idle = (0,)*8
            result = list(predict(c,[(1,)+idle[1:],setup,wait,done,idle,idle,
                                     setup,wait,idle,done]))
            self.assertEqual(result[2:4],[(0,)*5,(1,0,0,0,0)])
            self.assertEqual(result[4][-1],0 if mode=='posted' else 0xfe00)
            self.assertEqual(result[5],(0,0,0,0,0xfe00))
            self.assertEqual(result[-1],result[5])

    def test_control_failure_needs_specific_cause(self):
        info = dict(control='release',length=100,task='bus_controller_direct_design_v1')
        for index in (0,1,3):
            with self.assertRaises(ValueError):
                GATE.verify(info,dict(status='counterexample',check='pins',index=index,
                                      expected='0',actual='1'))
