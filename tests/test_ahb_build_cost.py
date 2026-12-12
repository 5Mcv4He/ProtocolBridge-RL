import copy,tempfile,unittest
from pathlib import Path
from task_families.ahb_to_apb_v1.generate import generate
from task_families.ahb_to_apb_v1.grade_inputs import derive
from task_families.ahb_to_apb_v1.grade_tb import render
from verification_components.ahb_build_v1.compare import freeze,conditions,fresh_checker,audit_fresh,save

C=dict(task_id='a2p_cost_probe_v1',base=0x100c,size=4100,transfer_bytes=[1,2,4],delivery='rtl_implementation')
CFG=dict(eda_env_script='/trusted/env.sh',ahb='/trusted/ahb',apb='/trusted/apb')

class MatchedBuildCost(unittest.TestCase):
    def test_all_applicable_controls_get_identical_obligation_schedule(self):
        for widths,controls,scenarios in (([1,2,4],13,21),([4],11,19)):
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'package';c=dict(C,transfer_bytes=widths);generate(c,p)
                v=derive(c,dict(public=101,terminal=211,heldout=307))['public'];b=freeze(p,v,CFG)['bank']
                self.assertEqual(len(b['rows']),controls)
                self.assertEqual(sum(len(conditions(r)) for r in b['rows']),scenarios)
                for r in b['rows']:
                    if r['fault']==11:self.assertEqual(conditions(r),((3,0),))
                    if r['fault']==7:self.assertEqual(conditions(r),((2,0),))
                    if r['fault']==8:self.assertEqual(conditions(r),((0,1),))

    def test_diagnostic_only_checker_change(self):
        v=derive(C,dict(public=1,terminal=2,heldout=3))['public']
        for i in (0,12):
            modified=fresh_checker(v,i)
            self.assertEqual(modified.replace('\n initial $display("PB_CONTROL selected=%0d",'+str(i)+');',''),render(len(v['vectors'])))
        for i in (-1,16,True,'0'):
            with self.assertRaises(ValueError):fresh_checker(v,i)

    def test_material_and_role_input_drift_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'package';generate(C,p);v=derive(C,dict(public=1,terminal=2,heldout=3))['public']
            bad=copy.deepcopy(v);bad['vectors'][0]['wait_cycles']=8
            with self.assertRaises(ValueError):freeze(p,bad,CFG)
            f=p/'controls/reference_direct.sv';f.write_text(f.read_text()+'\n// drift\n')
            with self.assertRaises(ValueError):freeze(p,v,CFG)

    def test_incomplete_execution_never_becomes_cost_success(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'package';generate(C,p);v=derive(C,dict(public=1,terminal=2,heldout=3))['public']
            out=root/'run';out.mkdir();f=freeze(p,v,CFG);f['environment_entry_sha256']='0'*64
            save(out/'freeze.json',f);save(out/'result.json',dict(schema='ahb-fresh-control-cost-v1',all_controls_expected=False))
            with self.assertRaisesRegex(ValueError,'Incomplete'):audit_fresh(p,v,CFG,out)
