import copy
import tempfile
import unittest
from pathlib import Path
from task_families.ahb_to_apb_v1.grade_inputs import derive, validate_input, expectations
from task_families.ahb_to_apb_v1.grade_tb import render
from task_families.ahb_to_apb_v1.grade import source_policy, grade
from task_families.ahb_to_apb_v1.grade_results import compile_result, simulation_result
from task_families.ahb_to_apb_v1.generate import reference

C=dict(task_id='a2p_grade_v1',base=0x100c,size=4100,transfer_bytes=[1,2,4],delivery='rtl_implementation')

class Inputs(unittest.TestCase):
    def test_roles_are_distinct_and_still_observe_required_behaviour(self):
        data=derive(C,dict(public=31,terminal=32,heldout=33))
        self.assertNotEqual(data['public']['vectors'],data['terminal']['vectors'])
        for role,value in data.items():
            self.assertEqual(validate_input(C,value),value)
            rows=value['vectors']
            self.assertEqual({r['wait_cycles'] for r in rows if r['apb']},set(range(8)))
            for addr in (C['base'],C['base']+C['size']-4):
                self.assertEqual({(r['write'],r['error']) for r in rows if r['address']==addr},{(0,0),(0,1),(1,0),(1,1)})
            self.assertEqual(rows[0]['data'],rows[1]['read_data'])
            self.assertIn('wait_seen',render(len(rows)))
    def test_frozen_input_rejects_tampering_and_type_coercion(self):
        value=derive(C,dict(public=31,terminal=32,heldout=33))['public']
        for field,replacement in [('read_data',0),('wait_cycles',8),('write',True)]:
            bad=copy.deepcopy(value);bad['vectors'][0][field]=replacement
            with self.assertRaises(ValueError):validate_input(C,bad)
        with self.assertRaises(ValueError):derive(C,dict(public=1,terminal=1,heldout=2))
    def test_random_state_is_independently_reconstructed_byte_by_byte(self):
        # Reconstruct from observed request fields without using map_request or
        # the producer's oracle. Failed writes leave the addressed bytes alone.
        value=derive(C,dict(public=101,terminal=102,heldout=103))['terminal'];mem={}
        for r in value['vectors']:
            addr,n=r['address'],1<<r['size_log2']
            valid=C['base']<=addr and addr+n<=C['base']+C['size']
            self.assertEqual(bool(r['apb']),valid)
            if valid and r['write'] and not r['error']:
                for lane in range(n):mem[addr+lane]=(r['data']>>(8*((addr+lane)&3)))&255
            if valid and not r['write'] and not r['error']:
                for lane in range(n):self.assertEqual((r['read_data']>>(8*((addr+lane)&3)))&255,mem.get(addr+lane,0))

class CandidateBoundary(unittest.TestCase):
    def test_legal_structure_and_rejected_simulation_access(self):
        good=reference(C);self.assertIsNone(source_policy(good))
        for text in ('',good+'\nmodule evil;endmodule',good.replace('read_q<=prdata;','$display("PASS");'),good.replace('read_q<=prdata;','read_q<=tb.reads[0];')):
            self.assertIsNotNone(source_policy(text))
    def test_invalid_source_does_not_create_a_build(self):
        value=derive(C,dict(public=1,terminal=2,heldout=3))['public']
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'source.sv').write_text('')
            r=grade(C,root/'source.sv',value,{},root/'result')
            self.assertIsNone(r['reward']);self.assertEqual(r['category'],'invalid_submission')
            self.assertFalse((root/'result/build').exists())

class Results(unittest.TestCase):
    def setUp(self):self.value=derive(C,dict(public=1,terminal=2,heldout=3))['public']
    def good(self,phase=0,pipeline=0):
        e=expectations(self.value,phase)
        text='PB_A2P_WAIT_BINS mask=ff\nPB_A2P_RESPONSE_IDENTITY addresses=2\nPB_A2P_OVERLAP observed=%d requested=%d\n'%(pipeline,pipeline)
        text+='PB_A2P_DONE accepted=%d completed=%d apb=%d monitor=%d errors=%d waits=%d\n'%(e['requests'],e['requests'],e['apb_transfers'],e['apb_transfers'],e['errors'],e['wait_edges'])
        if phase:text+='PB_A2P_RESET cancelled=1 stage=%d\n'%phase
        if phase==3:text+='PB_A2P_COMMIT_RESET external=1 retired=0 preserved_reads=1\n'
        return text+'UVM_ERROR : 0\nUVM_FATAL : 0\n'
    def test_success_requires_complete_actual_activity(self):
        for phase,pipeline in ((0,0),(1,0),(2,0),(3,0),(0,1)):
            good=self.good(phase,pipeline)
            self.assertEqual(simulation_result(good,0,self.value,phase,pipeline)['reward'],1)
            for bad in (good.replace('mask=ff','mask=7f'),good.replace('UVM_FATAL : 0',''),good+'UVM_ERROR : 0\n',good.replace('addresses=2','addresses=0')):
                self.assertIsNone(simulation_result(bad,0,self.value,phase,pipeline)['reward'])
    def test_classification_does_not_turn_environment_or_incomplete_run_into_rtl_failure(self):
        bad='UVM_ERROR file [PB_FUNCTION] Wrong AHB response\nUVM_ERROR : 1\nUVM_FATAL : 0\n'
        self.assertEqual(simulation_result(bad,0,self.value,0,0)['reward'],0)
        self.assertIsNone(simulation_result(bad+'PB_INFRA',0,self.value,0,0)['reward'])
        self.assertIsNone(simulation_result(bad,124,self.value,0,0)['reward'])
        self.assertEqual(simulation_result('PB_A2P_TIMEOUT accepted=0 completed=0\n',0,self.value,0,0)['category'],'test_timeout')
        self.assertIsNone(simulation_result(bad.replace('PB_FUNCTION','foreign'),0,self.value,0,0)['reward'])
    def test_compile_attribution(self):
        self.assertEqual(compile_result('Error-[SE] Syntax error\n"candidate.sv", 20\n',1)['reward'],0)
        self.assertIsNone(compile_result('Error-[SE] Syntax error\n"tb.sv", 20\n',1)['reward'])
        self.assertIsNone(compile_result('License checkout failed\nError-[SE] candidate.sv',1)['reward'])
