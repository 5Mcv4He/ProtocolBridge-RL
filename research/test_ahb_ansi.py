import unittest
from environment import ahb_consumer_v3 as engine
from environment.task_pool_v13 import match, REVIEW, ROOT, read
from environment.material_domains_v5 import load as historical


class Profile(unittest.TestCase):
    def test_scope(self):
        with self.assertRaises(ValueError):
            engine.load('ahb_router_v1')
        with self.assertRaises(ValueError):
            historical('ahb_to_apb_v1')
        for domain in engine.DOMAINS:
            deps = engine.required_sources(domain)
            self.assertIn('verification_components/rtl_interface_v1/ports.py',deps)
            self.assertIn('environment/ahb_semantic_v2.py',deps)
            self.assertFalse(engine._runtime.unchanged(dict(domain=domain,source_files={})))

    def test_identical_grouping_not_direction_or_order(self):
        src = (ROOT/read(REVIEW)['source']).read_text()
        self.assertEqual(engine.lexical_policy(src),'fixed_interface')
        self.assertIsNone(engine.source_policy(src))
        for old,new in [('input logic clk','output logic clk'),('clk,','signed clk,'),
                        ('[31:0] haddr','[0:31] haddr'),('haddr','hwdata'),('endmodule','$finish; endmodule')]:
            self.assertTrue(engine.source_policy(src.replace(old,new,1)))
        self.assertTrue(engine.source_policy(src.replace('rst_n','TEMP',1).replace('hsel','rst_n',1).replace('TEMP','hsel',1)))

    def test_old_hold_is_not_a_release(self):
        task = dict(task_id='t',domain='ahb_to_apb_v1',review_ids=[read(REVIEW)['id']],
                    admission_sha256='a',package_manifest_sha256='b')
        evidence = dict(task_id='t',domain='ahb_to_apb_v1',admission_sha256='a',manifest='b',status='suspended')
        self.assertTrue(match(task,evidence))
        for name in task:
            self.assertFalse(match(dict(task,**{name:'changed'}),evidence))

    def test_release_has_two_real_challenges(self):
        from environment.task_pool_v13 import STUDY, RELEASE, sha
        from collections import Counter
        release = read(RELEASE)
        old = read(REVIEW)
        self.assertEqual(release['review_sha256'],sha(REVIEW))
        self.assertEqual(release['entry_sha256'],sha(engine.__file__))
        self.assertEqual(release['source_review_sha256'],sha(STUDY/'source-review.json'))
        self.assertEqual(set(release['profiles']),set(engine.DOMAINS))
        for key, profile in release['profiles'].items():
            self.assertEqual(profile['model_requests'],0)
            self.assertEqual(profile['actual_sdk_calls'],6)
            self.assertEqual(profile['domain'],key)
            self.assertEqual([(r['role'],r['reward'],r['runs'],r['compile_exit']) for r in profile['grades']],
                             [('public',1,5,0),('terminal',1,5,0),('heldout',1,5,0),('public',0,1,0)])
            self.assertEqual(len({r['source_sha256'] for r in profile['grades'][:3]}),1)
            self.assertNotEqual(profile['grades'][0]['source_sha256'],profile['grades'][3]['source_sha256'])
        restored = read(STUDY/'pool-v13.json')
        prior = read(REVIEW.parent/'pool-v12.json')
        self.assertEqual((restored['count'],len(restored['withheld'])),(53,0))
        self.assertEqual(restored['ansi_release_sha256'],sha(RELEASE))
        basis = {r['task_id']:r for r in prior['tasks']+prior['withheld']}
        self.assertEqual(set(basis),{r['task_id'] for r in restored['tasks']})
        for item in restored['tasks']:
            expected = basis[item['task_id']]
            self.assertEqual(item['admission_sha256'],expected['admission_sha256'])
            self.assertEqual(item['runner']==engine.RUNNER,expected in prior['withheld'])
        self.assertEqual(Counter(r['domain'] for r in read(STUDY/'source-review.json')['rows']),
                         {'ahb_to_apb_v1':18,'ahb_to_apb_banked_v1':4})
        offline = read(STUDY/'offline.json')
        self.assertIsNone(old['reward'])
        self.assertEqual(offline['source_sha256'],old['source_sha256'])
        self.assertEqual((offline['offline_public_result'],offline['simulations']),(1,5))
        self.assertFalse(offline['model_feedback'])
