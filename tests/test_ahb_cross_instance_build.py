import copy,json,tempfile,unittest
from pathlib import Path
from task_families.ahb_to_apb_v1.generate import generate
from task_families.ahb_to_apb_v1.grade_inputs import one
from verification_components.ahb_shared_v1.materialize import materialize,checker
from verification_components.ahb_shared_v1.compare import inputs,SOURCES,ROOT
from task_families.ahb_to_apb_v1.control_bank import sha
from task_families.ahb_to_apb_v1.instance_controls import save

class CrossInstance(unittest.TestCase):
 def items(self,root):
  result=[]
  for i,(base,size,widths,seed) in enumerate([(0x100c,4100,[1,2,4],101),(0xffff0000,65536,[4],211)]):
   c=dict(task_id='a2p_shared_test_%d_v1'%i,base=base,size=size,transfer_bytes=widths,delivery='rtl_implementation');p=root/('p%d'%i);generate(c,p);result.append(dict(package=p,input=one(c,'public',seed)))
  return result
 def test_complete_counts_identity_and_canonical_sources(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);items=self.items(root);m=materialize(items,root/'bank')
   self.assertEqual([len(x['bank']['rows']) for x in m['instances']],[13,11]);self.assertEqual(len(m['rows']),24)
   self.assertEqual({r['index'] for r in m['rows']},set(range(24)))
   self.assertEqual([x['requests'] for x in m['instances']],[len(x['input']['vectors']) for x in items])
   self.assertEqual(m,materialize(items,root/'repeat'))
   for r in m['rows']:self.assertEqual(r['source_sha256'],sha(items[r['instance']]['package']/'controls'/(r['name']+'.sv')))
   text=(root/'bank/tb.sv').read_text();self.assertNotIn('[N]',text);self.assertIn('for(int i=0;i<N;i++)',text);self.assertIn('control belongs to another instance',text)
 def test_same_task_or_missing_instance_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);items=self.items(root)
   for wrong in ([items[0]],[items[0],items[0]]):
    with self.assertRaises(ValueError):materialize(wrong,root/'bad')
 def test_noncanonical_input_and_candidate_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);items=self.items(root);bad=copy.deepcopy(items);bad[0]['input']['vectors'][0]['address']+=4
   with self.assertRaises(ValueError):materialize(bad,root/'bad1')
   p=items[0]['package']/'controls/reference_direct.sv';p.write_text(p.read_text()+'\n// changed\n')
   with self.assertRaises(ValueError):materialize(items,root/'bad2')
 def test_changed_frozen_plan_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);items=self.items(root);rows=[]
   for i,x in enumerate(items):
    p=root/('input%d.json'%i);save(p,x['input']);rows.append(dict(package=str(x['package']),input=str(p),manifest_sha256=sha(x['package']/'manifest.json'),input_sha256=sha(p)))
   plan=dict(schema='ahb-cross-instance-comparison-v1',sources={n:sha(ROOT/n) for n in SOURCES},instances=rows,max_seconds=1800,order=['separate','shared'])
   self.assertEqual(len(inputs(plan)),2);plan['sources'].pop(next(iter(plan['sources'])))
   with self.assertRaises(ValueError):inputs(plan)

 def test_only_allocation_and_selection_change_checker(self):
  from task_families.ahb_to_apb_v1.grade_tb import render
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);items=self.items(root);m=materialize(items,root/'bank');text=(root/'bank/tb.sv').read_text();cap=max(x['requests'] for x in m['instances'])
   text=text.replace(' localparam int CAPACITY=%d; int N=0,instance_selection=-1,control_selection=-1;'%cap,' localparam int N=%d;'%cap).replace('[CAPACITY]','[N]')
   start=text.index('  string file;int fd,n;')+len('  string file;int fd,n;');end=text.index('  if(!$value$plusargs("vectors=%s",file))',start)
   text=text[:start]+'\n'+text[end:]
   self.assertEqual(text,render(cap))
