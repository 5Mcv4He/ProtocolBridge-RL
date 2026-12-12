import copy,json,tempfile,unittest
from pathlib import Path
from task_families.material_batch_v1 import ROOT,SOURCES,sha,semantic_key,validate,run,save
A=dict(task_id='a2p_batch_probe_v1',base=0x1010,size=260,transfer_bytes=[1,2,4],delivery='rtl_implementation')
R=dict(task_id='apb_register_batch_probe_v1',wait_cycles=1,registers=[dict(address=0,reset=0xabcdef12,write_mask=0xffffffff,access='rw'),dict(address=8,reset=0,write_mask=0,access='ro')])

def plan():return dict(schema='cross-domain-material-production-v1',sources={n:sha(ROOT/n) for n in SOURCES},contracts=[dict(domain='ahb_to_apb_v1',contract=A,engineering_change='Exact non-page aperture, byte/halfword lanes'),dict(domain='apb_register_v2',contract=R,engineering_change='Read-only peer, one Access wait')],excluded_semantics=[],limits=dict(max_candidates=2,minimum_free_bytes=1024**3))

class MaterialBatch(unittest.TestCase):
    def test_domain_and_semantic_duplicates_fail_before_production(self):
        p=plan();validate(p)
        c=copy.deepcopy(R);c['task_id']='apb_register_other_v1';c['registers'].reverse()
        self.assertEqual(semantic_key('apb_register_v2',R),semantic_key('apb_register_v2',c))
        p['contracts'][0]=dict(domain='apb_register_v2',contract=c,engineering_change='renamed')
        with self.assertRaises(ValueError):validate(p)
        p=plan();p['excluded_semantics']=[semantic_key('ahb_to_apb_v1',A)]
        with self.assertRaises(ValueError):validate(p)
        p=plan();p['contracts'][0]['domain']='os'
        with self.assertRaises(ValueError):validate(p)

    def test_resume_preserves_candidates_and_rejects_dependency_omission(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'plan.json';save(p,plan());out=root/'batch'
            r=run(p,out);self.assertEqual(r['static_checked'],2);self.assertEqual(r['industrial_admitted'],0)
            before={str(f.relative_to(out)):sha(f) for f in out.rglob('*') if f.is_file() and f.name!='.production.lock'}
            self.assertEqual(run(p,out),r)
            self.assertTrue(all(sha(out/n)==h for n,h in before.items()))
            (out/R['task_id']/'verification/tb.sv').unlink()
            with self.assertRaises(ValueError):run(p,out)

    def test_changed_freeze_and_forged_admission_fail(self):
        p=plan();p['sources'].pop(next(iter(p['sources'])))
        with self.assertRaises(ValueError):validate(p)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'plan.json';save(p,plan());out=root/'batch';run(p,out)
            receipt=out/(A['task_id']+'.json');r=json.loads(receipt.read_text());r['admitted']=True;save(receipt,r)
            with self.assertRaises(ValueError):run(p,out)
