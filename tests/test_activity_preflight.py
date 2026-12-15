from unittest import TestCase
from unittest.mock import patch

from scripts import activity_preflight_v5 as p


class ConsumerChecks(TestCase):
    def test_inventory(self):
        rows = list(p.profiles())
        self.assertTrue(rows)
        self.assertEqual(len({r['task_id'] for r in rows}),len(rows))
        for row in rows:
            meta,files = p.qualification(row)
            self.assertEqual(meta['gate_sha256'],row['gate'])
            self.assertIn('tasks/'+row['task_id']+'/workspace/'+meta['deliverable'],files)

    def test_ambiguous_or_empty(self):
        row = next(p.profiles())
        with patch.object(p,'profiles',return_value=[row]):
            for names in [[],['unknown'],[row['task_id']]*2]:
                with self.assertRaises(ValueError):
                    p.audit({},names)

    def test_cannot_choose_adapter_from_resources(self):
        row = p.pool.identity()
        data = {'config':'bogus','selectors':{row['base']:'another'},
                'feedback':'extra','runtime':'invalid','source_files':{}}
        z = p.bindings(row,data)
        self.assertEqual(z['runtime'],row['runtime'])
        self.assertEqual(z['feedback'],'category')
        self.assertTrue(z['source_files'])
        with self.assertRaises(ValueError):
            p.bindings(dict(row,start='bogus'),data)

    def test_challenges_actually_rejected(self):
        with patch.object(p.pool,'resolve',return_value='preflight'):
            with self.assertRaises(ValueError):
                p.challenges(dict(source_files={}),p.ROOT/'file')
