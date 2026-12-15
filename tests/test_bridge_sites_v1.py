import unittest

from task_families.bridge_sites_v1 import sites, pins, gate


class Repair(unittest.TestCase):
    def test_restricted_changes(self):
        for key,size in [('002',5),('003',8),('004',5)]:
            with self.subTest(key=key):
                raw = sites.fixture(key,True).encode()
                start = sites.fixture(key).encode()
                options = sites.choices(key)
                self.assertIn(raw,options)
                self.assertIn(start,options)
                self.assertEqual(len(set(options)),size)
                for item in options:
                    self.assertTrue(sites.accepts(key,item))
                    for other in [item+b' ',item.replace(b'module bridge',b'module x'),item+b'\x00',
                                  item.replace(b'endmodule',b'initial $finish; endmodule')]:
                        self.assertFalse(sites.accepts(key,other))
                self.assertIn(sites.SITES[key][0],sites.description(key))

    def test_no_evidence(self):
        for k in sites.SITES:
            with self.assertRaises(ValueError):
                pins.observe(k,'PB_DONE 0 0 0\n',0)
            f = sites.HOME/f'site-{k}-pin2-plan.json'
            z = sites.read(f)
            self.assertEqual(z['sources'].items() >= pins.dependencies().items(),True)
            self.assertEqual(len(z['controls']),len(list(gate.controls(k))))
            self.assertEqual(z['family'],sites.sha(gate.FAMILY))

    def test_build_accounting(self):
        from scripts.bridge_site_exchange_v1 import count
        grade = dict(schema='bridge-site-v1',verification_complete=True,evaluation_role='public',
                     compile_calls=1,compile_seconds=1,handoff={},reward=1)
        full = dict(grade,evaluation_role='terminal',campaign={},compile_calls=2)
        self.assertEqual(count([grade,full]),3)
        self.assertEqual(count([grade,dict(grade,evaluation_role='terminal',reward=0)]),2)
        for other in [dict(grade,evaluation_role='terminal'),dict(grade,evaluation_role='heldout'),
                      dict(full,compile_calls=1),dict(grade,campaign={})]:
            with self.assertRaises(ValueError):
                count([other])
