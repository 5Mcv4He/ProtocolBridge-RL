"""Exercise token attribution on already audited provider records."""
import unittest

from research.cross_model_edit_cost import ROOT, measure, read


class Attribution(unittest.TestCase):
    def test_restored_is_not_unchanged(self):
        rows = [measure(read(f)) for f in (ROOT/'continuation/training').glob('*.json')]
        self.assertGreater(sum(r['counts']['restored'] for r in rows),0)
        for r in rows:
            c = r['counts']
            self.assertEqual(c['edits'],c['unchanged']+c['restored']+c['novel'])
            self.assertLessEqual(c['after_delivered_same_hash'],c['unchanged'])
            self.assertEqual(c['exclusive_tokens'],c['exclusive_prompt']+c['exclusive_output'])

    def test_original_provider_responses(self):
        r=read(ROOT/'derived/training/qwen-early_completion.json')
        d=measure(r)
        self.assertEqual(d['counts']['unchanged'],10)
        self.assertEqual(len({v['request'] for v in d['detail']}),d['counts']['exclusive_requests'])
        self.assertLess(d['counts']['exclusive_tokens'],d['counts']['tokens'])
        event=next(e for e in r['trace'] if e['action']['tool']=='edit')
        event['observation']['source_sha256']='0'*64
        with self.assertRaises(ValueError):
            measure(r)
