import unittest
from task_families.ahb_router_v1.materials import initial, reference
from task_families.ahb_router_v1.roles import derive
from task_families.ahb_router_v1.policy import source_policy
from task_families.ahb_router_v1.grade import materials, classify


class RoutedGrades(unittest.TestCase):
    def setUp(self):
        self.c=dict(task_id='a2pr_test_v1',windows=[[4,16],[32,32]],transfer_bytes=[1,2,4],
                    delivery='rtl_implementation')
        self.seeds=dict(public=10,terminal=20,heldout=30)

    def test_interface_preserves_axes_and_grouping(self):
        ref=reference(self.c)
        self.assertIsNone(source_policy(ref,self.c))
        self.assertIsNone(source_policy(ref.replace('clk,rst_n','clk,input wire rst_n'),self.c))
        for bad in ('[63:0]','[31:0][1:0]','[0:1][31:0]'):
            self.assertIsNotNone(source_policy(ref.replace('[1:0][31:0]',bad),self.c))

    def test_scope(self):
        for bad in ('initial $finish;', 'assign foo = tb.pending;', 'bind tb something x();',
                    'always_comb force hreadyout=0;', 'assign foo = $root.tb.err;'):
            self.assertIsNotNone(source_policy(initial(self.c).replace('endmodule',bad+' endmodule'),self.c))

    def test_frozen_roles(self):
        roles=derive(self.c,self.seeds)
        self.assertEqual(len({materials(self.c,v)['target-0.txt'] for v in roles.values()}),3)
        for v in roles.values():
            for i,rows in enumerate(v['suites']):
                self.assertEqual(rows[0]['target'],i)
                self.assertEqual(rows[0]['data'],rows[1]['read_data'])
                self.assertEqual(rows[10]['data'],rows[12]['read_data'])
        v=roles['terminal']
        v['suites'][1][1]['read_data']^=1
        with self.assertRaises(ValueError):
            materials(self.c,v)
        with self.assertRaises(ValueError):
            derive(self.c,dict(self.seeds,public=20))

    def test_incomplete_or_infrastructure_is_not_candidate_failure(self):
        text='UVM_ERROR x [PB_FUNCTION] Wrong AHB response\nUVM_ERROR : 1\nUVM_FATAL : 0\n'
        for rc,log in [(124,text),(1,text),(0,text+'PB_INFRA'),(0,text.splitlines()[0])]:
            self.assertIsNone(classify(log,rc,[],0,0,0,2)['reward'])
        self.assertEqual(classify(text,0,[],0,0,0,2)['reward'],0)

    def test_three_full_targets_fit_with_all_roles(self):
        c=dict(self.c,windows=[[0,4096],[4096,4096],[16384,4096]])
        suites=derive(c,self.seeds)['heldout']['suites']
        self.assertEqual(len(suites),3)
        self.assertTrue(all(140<len(x)<=160 for x in suites))
