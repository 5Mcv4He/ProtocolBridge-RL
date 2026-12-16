from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research import cross_model_fifo_edit as edit, cross_model_fifo_gate as gate
from research import cross_model_continuation as branch, cross_model_transfer as transfer


class RepairStimuli(unittest.TestCase):
    def test_sharp_lengths(self):
        for depth in (2,3,5):
            proof,good=edit.boundary(depth)
            self.assertEqual(proof['tight_length_signatures'],[4]*4)
            self.assertEqual(len(good),depth+4)
        d,seq,_=edit.seed('qwen',edit.DETECT)
        self.assertEqual(len(seq),8)
        self.assertTrue(edit.sufficient(seq,'detect'))
        self.assertFalse(edit.sufficient(seq,'isolate'))
        self.assertEqual(edit.collisions(seq),[['reject_full_exchange','compare_new_id']])
        with self.assertRaises(ValueError):
            edit.repair(seq,'detect')

    def test_applied_controls(self):
        for trial,expected in zip(gate.SCHEDULE,[1,3,1]):
            _,info,answer=gate.evidence(trial)
            self.assertEqual(info['budget'],expected)
            self.assertEqual([s['reward'] for s in info['subset_runs']],[0]*((1<<expected)-1)+[1])
            grader=object.__new__(gate.EditBank)
            grader.c=edit.C
            grader.info=info
            grader.goal=info['goal']
            for label,(raw,target) in gate.cases(trial).items():
                if target is None:
                    with self.assertRaises(ValueError):
                        edit.check_scope(info,raw)
                    with TemporaryDirectory() as tmp:
                        source=Path(tmp)/'tests.json'
                        source.write_bytes(raw)
                        dest=Path(tmp)/'invalid'
                        result=grader.grade(source,dest,'terminal')
                        self.assertEqual(result['category'],'invalid_submission')
                        h=sha256(raw).hexdigest()
                        self.assertEqual(result,gate.reduction.replay(grader,dest,'terminal',h))
                        with self.assertRaises(ValueError):
                            gate.reduction.replay(grader,dest,'heldout',h)
                else:
                    seq=edit.check_scope(info,raw)
                    self.assertIsNone(grader.rejection(raw,'public'))
                    self.assertEqual(target,edit.sufficient(seq,info['goal']))
            self.assertEqual(edit.check_scope(info,json.dumps(answer).encode()),answer)

    def test_no_one_cell_isolation(self):
        _,seq,goal=edit.seed('deepseek',edit.ISOLATE)
        representatives=list(edit.edits(seq,1))
        self.assertEqual(len(representatives),270)
        self.assertFalse(any(edit.sufficient(x,goal) for x in representatives))

    def test_starter_only(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/'starter'
            meta,_=edit.material('deepseek',edit.DETECT,folder)
            self.assertEqual(sorted(p.name for p in folder.iterdir()),['spec.md','tests.json'])
            self.assertEqual(edit.sha(folder/'spec.md'),meta['spec'])
            self.assertEqual(edit.sha(folder/'tests.json'),meta['source'])

    def test_schedule_and_evaluation(self):
        slots=list(branch.schedule())
        self.assertEqual(len(set(s['trial'] for s in slots)),10)
        self.assertEqual({(s['parent'],s['provider']) for s in slots},
                         set(product(branch.ORIGINS,branch.MODELS)))
        row=dict(trial='t',submitted=True,source='a',reward=1)
        other=dict(row,reward=0)
        self.assertEqual(transfer.compare(row,other),'pass/fail')
        for patch in [dict(source='b'),dict(trial='u'),dict(reward=True)]:
            with self.assertRaises(ValueError):
                transfer.compare(row,dict(other,**patch))


class StrobeSweep(unittest.TestCase):
    def test_bound_to_last_edit(self):
        from research import cross_model_mask as mask
        data=edit.read(mask.OUTPUT)
        self.assertEqual(mask.verify(data),{'qwen':(46,5),'deepseek':(121,16)})
        data['records']['qwen']['runs'][1]['row']=2
        with self.assertRaises(ValueError):
            mask.verify(data)
