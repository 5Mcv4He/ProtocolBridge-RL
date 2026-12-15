from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research import cross_model_dispatch as d

BASE = Path('experiments/cross-model-v1/registry')


class TestDispatch(unittest.TestCase):
    def test_both_sides_need_resources(self):
        _,matrix = d.c.inventory(BASE)
        with tempfile.TemporaryDirectory() as t, patch.object(d.c,'endpoint'), patch.object(d.c,'reserve'):
            root = Path(t)
            budget = dict(providers={'deepseek':dict(max_starts=1),'qwen':dict(max_starts=1)})
            (root/'qwen-used').mkdir()
            with self.assertRaisesRegex(ValueError,'qwen'):
                d.admit_pair(root,budget,matrix[0])
            (root/matrix[1]['trial']).mkdir()
            with self.assertRaisesRegex(ValueError,'Unsealed'):
                d.next_slot(root,matrix,'unused')

    def test_interrupted_pair_and_order(self):
        entries,matrix = d.c.inventory(BASE)
        done = []
        def execute(policy,root,registry,bundle,provider,check,count):
            slot = matrix[len(done)]
            self.assertEqual(provider,slot['provider'])
            self.assertEqual(count,1)
            check(entries[slot['condition']])
            done.append(slot['trial'])
        def state(path,slot,h):
            return 'sealed' if path.name in done else 'pending'
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)/'out'
            policy = root.with_name('policy.json')
            d.c.save(policy,dict(mode='paired',providers=dict.fromkeys(d.MODELS),
                       enabled=sorted({s['task'] for s in matrix}),index=d.sha(BASE/'index.json'),
                       root=str(root),bindings=d.sha(BASE/'index.json')))
            with patch.object(d,'admit_pair'), patch.object(d.c,'execute',execute), \
                 patch.object(d.c,'inspect_trial',state), patch.object(d.c,'resource_check'):
                for count in (1,3):
                    result = d.dispatch(BASE,BASE/'index.json',root,policy,None,count)
                    self.assertEqual(len(result),count)
                self.assertEqual(done,[s['trial'] for s in matrix[:4]])
                done.extend(s['trial'] for s in matrix[4:])
                self.assertEqual(d.dispatch(BASE,BASE/'index.json',root,policy,None,1),[])
