import unittest
from task_families.ahb_to_apb_v1.contract import validate,map_request,obligations

class ContractTests(unittest.TestCase):
 def setUp(self):self.c=dict(task_id='a2p_lanes_v1',base=0x100c,size=4100,transfer_bytes=[1,2,4],delivery='rtl_implementation')
 def test_independent_lane_examples(self):
  self.assertEqual(map_request(self.c,0x1011,1,True,0x12ab3456)['strobe'],2)
  r=map_request(self.c,0x1012,2,True,0x12ab3456)
  self.assertEqual((r['address'],r['strobe'],r['data']),(4,12,0x12ab3456))
  self.assertEqual(map_request(self.c,0x2000,4,False)['address'],0xff4)
 def test_error_does_not_issue_apb(self):
  for address,size in [(0x100b,1),(0x100d,2),(0x2010,4),(0x100c,8)]:
   self.assertEqual(map_request(self.c,address,size,True),dict(apb=False,response='ERROR',error_cycles=2))
 def test_parameter_obligations(self):
  self.assertIn('BYTE_LANE_MAPPING',obligations(self.c))
  self.c['transfer_bytes']=[4]
  self.assertIn('UNSUPPORTED_SIZE_REJECTION',obligations(self.c))
  self.assertFalse(map_request(self.c,0x100c,1,False)['apb'])
 def test_invalid_wrap(self):
  self.c.update(base=0xfffffffc,size=8)
  with self.assertRaises(ValueError):validate(self.c)

if __name__=='__main__':unittest.main()

class ProductionTests(unittest.TestCase):
    def test_byte_oracle_preserves_other_lanes(self):
        from task_families.ahb_to_apb_v1.generate import vectors
        c=dict(task_id='a2p_lane_check_v1',base=0x100c,size=4100,transfer_bytes=[1,2,4],delivery='rtl_implementation')
        rows=vectors(c)
        updates=[r for r in rows if r['write'] and r['size_log2']==0]
        self.assertEqual([r['strobe'] for r in updates],[1,2,4,8])
        for row in updates:
            pos=rows.index(row)
            expected=rows[pos+1]['read_data']
            lane=row['address']%4
            self.assertEqual((expected>>(8*lane))&255,0x51+lane)
        self.assertEqual(rows[-9]['read_data'],0x71d12fab)

    def test_word_contract_excludes_equivalent_strobe_mutant(self):
        import tempfile,json
        from pathlib import Path
        from task_families.ahb_to_apb_v1.generate import generate
        c=dict(task_id='a2p_word_check_v1',base=0,size=16,transfer_bytes=[4],delivery='rtl_implementation')
        with tempfile.TemporaryDirectory() as tmp:
            m=generate(c,Path(tmp)/'task')
            self.assertNotIn(2,[x['fault'] for x in m['controls']])
            self.assertFalse(m['admitted'])
            self.assertEqual(len(m['controls']),10)

    def test_error_only_aperture_rejected(self):
        from task_families.ahb_to_apb_v1.contract import validate
        with self.assertRaises(ValueError):
            validate(dict(task_id='a2p_tiny_v1',base=0,size=4,transfer_bytes=[4],delivery='rtl_implementation'))

class BindingTests(unittest.TestCase):
    def test_complete_dependencies_and_controls_required(self):
        import tempfile,json
        from pathlib import Path
        from task_families.ahb_to_apb_v1.generate import generate
        from task_families.ahb_to_apb_v1.control_bank import materialize
        c=dict(task_id='a2p_binding_v1',base=0x108,size=20,transfer_bytes=[1,2,4],delivery='rtl_implementation')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);m=generate(c,root/'task');p=root/'task/manifest.json'
            materialize(root/'task',root/'ok')
            for field,key in [('producer_files','tb.sv.in'),('files','tb.sv')]:
                bad=json.loads(json.dumps(m));del bad[field][key];p.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):materialize(root/'task',root/'bad')
            bad=json.loads(json.dumps(m));bad['controls']=bad['controls'][:-1];p.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):materialize(root/'task',root/'bad')
            bad=json.loads(json.dumps(m));bad['controls'][0]['path']='../../outside.sv';p.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):materialize(root/'task',root/'bad')

class ResponseIdentityTests(unittest.TestCase):
    def test_response_is_not_an_address_function_and_failed_write_is_inert(self):
        from task_families.ahb_to_apb_v1.generate import vectors
        for sizes in ([4], [1,2,4]):
            c=dict(task_id='a2p_identity_v1',base=0x100c,size=4100,transfer_bytes=sizes,delivery='rtl_implementation')
            rows=vectors(c)
            for addr in (c['base'],c['base']+c['size']-4):
                self.assertEqual({(r['write'],r['error']) for r in rows if r['address']==addr}, {(0,0),(0,1),(1,0),(1,1)})
            for offset in (-8,-4):
                good_write,bad_write,read,bad_read=rows[offset:offset+4 if offset+4 else None]
                self.assertEqual(good_write['data'], read['read_data'])
                self.assertNotEqual(bad_write['data'], read['read_data'])
                self.assertEqual((bad_write['error'],bad_read['error']),(1,1))
